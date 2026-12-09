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


def register_routes(app, ctx):
    @app.route('/admin/registrations/<request_id>/approve', methods=['POST'])
    @login_required
    @admin_required
    def admin_approve_registration(request_id):
        entry = ctx.registrations.take(request_id)
        if entry is None:
            flash('Request not found.', 'danger')
            return redirect(url_for('admin_dashboard'))
        # temporary password, shown once to the administrator: the user has to change it at the first login
        while True:
            password = secrets.token_urlsafe(12)
            if check_password(password, entry['callsign']) is None:
                break
        success, message = ctx.user_manager.add_user(entry['callsign'], password, 'user', must_change_password=True)
        if not success:
            flash(f'Error: {message}', 'danger')
            return redirect(url_for('admin_dashboard'))
        ctx.logger.info(f"Registration of {entry['callsign']} approved by {current_user.username}.")
        body = (f"Hello {entry['callsign']},\n\nyour account on {request.host_url} has been approved.\n\n"
                f"Username: {entry['callsign']}\nTemporary password: {password}\n\n"
                f"Log in at {request.host_url}login : you will be asked to choose a new password.\n")
        subject = f"Your account on {(ctx.cfg or {}).get('mycallsign', '')} DX cluster"
        mailto = f"mailto:{urllib.parse.quote(entry['email'])}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
        return ctx.render_admin(approved={'username': entry['callsign'], 'password': password,
                                          'email': entry['email'], 'mailto': mailto})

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

    @app.route('/admin', methods=['GET'])
    @login_required
    @admin_required
    def admin_dashboard():
        return ctx.render_admin()

    @app.route('/admin/add_user', methods=['POST'])
    @login_required
    @admin_required
    def admin_add_user():
        form = UserForm()
        if form.validate_on_submit():
            username = form.username.data
            password = form.password.data
            profile = form.profile.data
            success, message = ctx.user_manager.add_user(username, password, profile, must_change_password=True)
            if success:
                flash(f'User "{username}" added successfully.', 'success')
            else:
                flash(f'Error: {message}', 'danger')
                ctx.logger.error(f"Error adding user {username} by admin: {message}")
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
            return redirect(url_for('admin_dashboard'))

        success, message = ctx.user_manager.delete_user(username)
        if success:
            flash(f'User "{username}" deleted successfully.', 'success')
        else:
            flash(f'Error: {message}', 'danger')
            ctx.logger.error(f"Error deleting user {username} by admin: {message}")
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
            if success:
                flash(f'Password for "{username}" updated successfully.', 'success')
            else:
                flash(f'Error updating password: {message}', 'danger')
                ctx.logger.error(f"Error updating password for {username} by admin: {message}")
        else:
            flash('New password not provided.', 'danger')
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/update_user_profile/<username>', methods=['POST'])
    @login_required
    @admin_required
    def admin_update_user_profile(username):
        # keeps at least one administrator: the one who is working
        if username == current_user.username:
            flash('You cannot change your own profile!', 'danger')
            return redirect(url_for('admin_dashboard'))

        new_profile = request.form.get('new_profile_for_' + username)
        if new_profile:
            success, message = ctx.user_manager.update_user_profile(username, new_profile)
            if success:
                flash(f'Profile for "{username}" updated successfully to "{new_profile}".', 'success')
            else:
                flash(f'Error updating profile: {message}', 'danger')
                ctx.logger.error(f"Error updating profile for {username} by admin: {message}")
        else:
            flash('New profile not provided.', 'danger')
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/update_config', methods=['POST'])
    @login_required
    @admin_required
    def admin_update_config():
        configurations_data = request.form.get('configurations_data')
        if not configurations_data:
            flash('No configuration data received.', 'error')
            return redirect(url_for('admin_dashboard'))

        try:
            new_cfg = restore_secrets(json.loads(configurations_data), ctx.cfg)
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
        return redirect(url_for('admin_dashboard'))
