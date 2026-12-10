"""Administration: users, registration requests, configuration."""
import json
import secrets
import urllib.parse

from flask import redirect, url_for, flash, request
from flask_login import login_required, current_user

from lib.config_schema import validate_config, restore_secrets
from lib.forms import UserForm
from lib.password_policy import check_password
from lib.web.helpers import admin_required


def _report(ctx, success, message, done, failed, logged):
    """Tell the administrator how an operation ended; the errors are also logged."""
    if success:
        flash(done, 'success')
    else:
        flash(failed + message, 'danger')
        if logged:
            ctx.logger.error(logged + message)


def _temporary_password(callsign):
    """A password for a new user, that follows the rules: he has to change it at the first login."""
    while True:
        password = secrets.token_urlsafe(12)
        if check_password(password, callsign) is None:
            return password


def _approval_mailto(ctx, entry, password):
    """Link that opens the mail program with the credentials, to send them to the new user."""
    body = (f"Hello {entry['callsign']},\n\nyour account on {request.host_url} has been approved.\n\n"
            f"Username: {entry['callsign']}\nTemporary password: {password}\n\n"
            f"Log in at {request.host_url}login : you will be asked to choose a new password.\n")
    subject = f"Your account on {(ctx.cfg or {}).get('mycallsign', '')} DX cluster"
    return (f"mailto:{urllib.parse.quote(entry['email'])}?subject={urllib.parse.quote(subject)}"
            f"&body={urllib.parse.quote(body)}")


def _registration_routes(app, ctx):
    @app.route('/admin/registrations/<request_id>/approve', methods=['POST'])
    @login_required
    @admin_required
    def admin_approve_registration(request_id):
        entry = ctx.registrations.take(request_id)
        if entry is None:
            flash('Request not found.', 'danger')
            return redirect(url_for('admin_dashboard'))
        # temporary password, shown once to the administrator
        password = _temporary_password(entry['callsign'])
        success, message = ctx.user_manager.add_user(entry['callsign'], password, 'user', must_change_password=True)
        if not success:
            flash(f'Error: {message}', 'danger')
            return redirect(url_for('admin_dashboard'))
        ctx.logger.info(f"Registration of {entry['callsign']} approved by {current_user.username}.")
        return ctx.render_admin(approved={'username': entry['callsign'], 'password': password,
                                          'email': entry['email'],
                                          'mailto': _approval_mailto(ctx, entry, password)})

    @app.route('/admin/registrations/<request_id>/reject', methods=['POST'])
    @login_required
    @admin_required
    def admin_reject_registration(request_id):
        entry = ctx.registrations.take(request_id)
        if entry is None:
            flash('Request not found.', 'danger')
        else:
            ctx.logger.info(f"Registration of {entry['callsign']} rejected by {current_user.username}.")
            flash(f"Request of {entry['callsign']} rejected and deleted.", 'success')
        return redirect(url_for('admin_dashboard'))


def _user_routes(app, ctx):
    @app.route('/admin/add_user', methods=['POST'])
    @login_required
    @admin_required
    def admin_add_user():
        form = UserForm()
        if form.validate_on_submit():
            username = form.username.data
            success, message = ctx.user_manager.add_user(username, form.password.data, form.profile.data,
                                                         must_change_password=True)
            _report(ctx, success, message, f'User "{username}" added successfully.', 'Error: ',
                    f"Error adding user {username} by admin: ")
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    flash(f"Error in field '{field}': {error}", 'danger')
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/delete_user/<username>', methods=['POST'])
    @login_required
    @admin_required
    def admin_delete_user(username):
        if username == current_user.username:
            flash('You cannot delete your own account!', 'danger')
        else:
            success, message = ctx.user_manager.delete_user(username)
            _report(ctx, success, message, f'User "{username}" deleted successfully.', 'Error: ',
                    f"Error deleting user {username} by admin: ")
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/update_user_password/<username>', methods=['POST'])
    @login_required
    @admin_required
    def admin_update_user_password(username):
        new_password = request.form.get('new_password_for_' + username)
        reason = check_password(new_password, username) if new_password else None
        if reason:
            flash(reason, 'danger')
        elif new_password:
            # the user will have to choose a new one at the next login
            success, message = ctx.user_manager.update_user_password(username, new_password, must_change_password=True)
            _report(ctx, success, message, f'Password for "{username}" updated successfully.',
                    'Error updating password: ', f"Error updating password for {username} by admin: ")
        else:
            flash('New password not provided.', 'danger')
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/update_user_profile/<username>', methods=['POST'])
    @login_required
    @admin_required
    def admin_update_user_profile(username):
        new_profile = request.form.get('new_profile_for_' + username)
        if username == current_user.username:
            # keeps at least one administrator: the one who is working
            flash('You cannot change your own profile!', 'danger')
        elif new_profile:
            success, message = ctx.user_manager.update_user_profile(username, new_profile)
            _report(ctx, success, message, f'Profile for "{username}" updated successfully to "{new_profile}".',
                    'Error updating profile: ', f"Error updating profile for {username} by admin: ")
        else:
            flash('New profile not provided.', 'danger')
        return redirect(url_for('admin_dashboard'))


def _save_configuration(ctx, text):
    """Validate and save the configuration written in the administration page."""
    try:
        new_cfg = restore_secrets(json.loads(text), ctx.cfg)
        errors = validate_config(new_cfg)
        if errors:
            flash('Configuration not saved: ' + '; '.join(errors), 'danger')
        elif ctx.config.save_config(new_cfg):
            ctx.data_manager._init_data_objects()
            flash('Configuration updated!', 'success')
        else:
            flash('Error saving configuration.', 'error')
    except json.JSONDecodeError as e:
        flash(f'Not valid JSON: {e}', 'error')
    except Exception as e:
        flash(f'Unexpected error: {e}', 'error')


def _configuration_routes(app, ctx):
    @app.route('/admin', methods=['GET'])
    @login_required
    @admin_required
    def admin_dashboard():
        return ctx.render_admin()

    @app.route('/admin/update_config', methods=['POST'])
    @login_required
    @admin_required
    def admin_update_config():
        configurations_data = request.form.get('configurations_data')
        if configurations_data:
            _save_configuration(ctx, configurations_data)
        else:
            flash('No configuration data received.', 'error')
        return redirect(url_for('admin_dashboard'))


def register_routes(app, ctx):
    _registration_routes(app, ctx)
    _configuration_routes(app, ctx)
    _user_routes(app, ctx)
