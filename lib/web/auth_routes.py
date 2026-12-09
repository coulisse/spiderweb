"""Login, logout, password change and request of an account."""
import flask
from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user

from lib.forms import LoginForm, ChangePasswordForm, RegisterForm
from lib.registrations import clean_callsign, valid_callsign, valid_email
from lib.util import is_local_path


def register_routes(app, ctx):
    @app.route('/login', methods=['GET', 'POST'])
    def login():
        form = LoginForm()
        if form.validate_on_submit():
            username = form.username.data
            password = form.password.data
            client = request.remote_addr
            wait = ctx.login_throttle.retry_after(client)
            if wait:
                ctx.logger.warning(f"Login refused for {client}: too many failed attempts.")
                flash(f'Too many failed attempts. Try again in {-(-wait // 60)} minute(s).', 'danger')
                return render_template('login.html', form=form), 429
            user = ctx.user_manager.verify_user(username, password)
            if user:
                ctx.login_throttle.success(client)
                login_user(user)
                ctx.logger.info(f"User {username} logged in successfully.")
                flash('Login successful!', 'success')
                if user.must_change_password:
                    return redirect(url_for('change_password'))
                next_page = request.args.get('next')
                return redirect(next_page if is_local_path(next_page) else url_for('spots'))
            else:
                ctx.login_throttle.failure(client)
                flash('Login failed. Check your username and password.', 'danger')
                ctx.logger.warning(f"Login attempt failed for username: {username}")
        return render_template('login.html', form=form)

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        """Request of an account: it has to be approved by an administrator (issue #35)."""
        if not (ctx.cfg or {}).get('registration_enabled') is True:
            flask.abort(404)
        form = RegisterForm()
        if form.validate_on_submit():
            client = request.remote_addr
            callsign = clean_callsign(form.callsign.data)
            email = form.email.data.strip()
            if ctx.registration_throttle.retry_after(client):
                flash('Too many requests. Try again later.', 'danger')
            elif form.website.data:
                ctx.logger.warning(f"Registration from {client}: trap field filled.")
                flash('Request received. The sysop will contact you by email.', 'success')   # nothing is stored
            elif not valid_callsign(callsign):
                flash('Enter a valid callsign, only letters and numbers.', 'danger')
            elif not valid_email(email):
                flash('Enter a valid email address.', 'danger')
            else:
                ctx.registration_throttle.failure(client)
                if ctx.user_manager.get_user_by_username(callsign):
                    # same answer as a new request: nobody can find out which callsigns have an account
                    ctx.logger.info(f"Registration request for existing user {callsign}.")
                    flash('Request received. The sysop will contact you by email.', 'success')
                elif ctx.registrations.add(callsign, email):
                    ctx.logger.info(f"Registration request for {callsign}.")
                    flash('Request received. The sysop will contact you by email.', 'success')
                else:
                    flash('Too many requests waiting. Try again later.', 'danger')
            return redirect(url_for('register'))
        return render_template('register.html', form=form)

    @app.route('/logout')
    @login_required
    def logout():
        logout_user()
        flash('You have been logged out.', 'info')
        return redirect(url_for('spots'))

    @app.route('/change_password', methods=['GET', 'POST'])
    @login_required
    def change_password():
        form = ChangePasswordForm()
        form.current_username = current_user.username
        if form.validate_on_submit():
            old_password = form.old_password.data
            new_password = form.new_password.data
            if not ctx.user_manager.verify_user(current_user.username, old_password):
                flash('Old password is not correct.', 'danger')
                return render_template('change_password.html', form=form)
            success, message = ctx.user_manager.update_user_password(current_user.username, new_password)
            if success:
                flash('Password changed successfully! Please log in again with your new password.', 'success')
                logout_user()
                return redirect(url_for('login'))
            else:
                flash(f'Error changing password: {message}', 'danger')
                ctx.logger.error(f"Password change error for {current_user.username}: {message}")
        return render_template('change_password.html', form=form)
