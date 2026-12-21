"""Administration: users, registration requests, configuration."""
import json

from flask import redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user

import lib.constants as CONST
from lib import config_form, env_config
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


def _registration_routes(app, ctx):
    @app.route('/admin/registrations/<username>/approve', methods=['POST'])
    @login_required
    @admin_required
    def admin_approve_registration(username):
        user = ctx.user_manager.get_user_by_username(username)
        if user is None or user.is_active:
            flash('Request not found.', 'danger')
        else:
            ctx.user_manager.approve_user(user.username)
            ctx.logger.info(f"Registration of {user.username} approved by {current_user.username}.")
            flash(f'Registration of {user.username} approved: the user can log in now.', 'success')
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/registrations/<username>/reject', methods=['POST'])
    @login_required
    @admin_required
    def admin_reject_registration(username):
        if ctx.user_manager.reject_user(username):
            ctx.logger.info(f"Registration of {username} rejected by {current_user.username}.")
            flash(f'Registration of {username} rejected and deleted.', 'success')
        else:
            flash('Request not found.', 'danger')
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
        if username == CONST.DEFAULT_ADMIN_USERNAME and env_config.admin_password() is not None:
            flash(f'The password of {username} is set by the environment: it cannot be changed here.', 'danger')
            return redirect(url_for('admin_dashboard'))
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

    @app.route('/admin/user_mfa_off/<username>', methods=['POST'])
    @login_required
    @admin_required
    def admin_user_mfa_off(username):
        """For who has lost the phone and the recovery codes."""
        if ctx.user_manager.disable_mfa(username):
            ctx.logger.info(f"Two-step verification of {username} turned off by {current_user.username}.")
            flash(f'Two-step verification of "{username}" turned off.', 'success')
        else:
            flash('User not found.', 'danger')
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


def _store_configuration(ctx, new_cfg):
    """Save a configuration that has been validated and tell the administrator. True if it has been saved."""
    ignored = env_config.differences(new_cfg)
    if ctx.config.save_config(new_cfg):
        ctx.data_manager.reload_in_background()      # slow: the page does not wait for it
        if ignored:
            flash('Not changed, because they are set by environment variables: ' + ', '.join(sorted(ignored)) + '.', 'warning')
        flash('Configuration saved. The data are being updated: it can take a few minutes, '
              'meanwhile the site uses the previous ones.', 'success')
        return True
    flash('Error saving configuration.', 'error')
    return False


def _save_configuration(ctx, text):
    """Validate and save the configuration written in the administration page."""
    try:
        new_cfg = restore_secrets(json.loads(text), ctx.cfg)
        errors = validate_config(new_cfg)
        if errors:
            flash('Configuration not saved: ' + '; '.join(errors), 'danger')
        else:
            _store_configuration(ctx, new_cfg)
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

    @app.route('/admin/reload_status', methods=['GET'])
    @login_required
    @admin_required
    def admin_reload_status():
        """Used by the administration page to say if the data are still being updated after a change of the configuration."""
        data = ctx.data_manager
        return jsonify(busy=bool(data.reloading), error=data.reload_error)

    @app.route('/admin/update_config_form', methods=['POST'])
    @login_required
    @admin_required
    def admin_update_config_form():
        """The configuration edited with the form: the stored configuration is changed only where the form says."""
        new_cfg, problems = config_form.apply_form(ctx.cfg or {}, request.form)
        problems, others = config_form.check(new_cfg, problems)
        if problems or others:
            flash('Configuration not saved: fix the fields marked in red.' if problems else
                  'Configuration not saved: ' + '; '.join(others), 'danger')
            return ctx.render_admin(request.form, problems, others), 400
        _store_configuration(ctx, new_cfg)
        return redirect(url_for('admin_dashboard'))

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
