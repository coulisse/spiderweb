"""Login, logout, password change and request of an account."""
import flask
from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user

from lib.forms import LoginForm, ChangePasswordForm, RegisterForm
from lib.registrations import clean_callsign, valid_callsign, valid_email
from lib.util import is_local_path

REQUEST_RECEIVED = 'Request received. The sysop will contact you by email.'


def _logged_in(ctx, user):
    login_user(user)
    ctx.logger.info(f"User {user.username} logged in successfully.")
    flash('Login successful!', 'success')
    if user.must_change_password:
        return redirect(url_for('change_password'))
    next_page = request.args.get('next')
    return redirect(next_page if is_local_path(next_page) else url_for('spots'))


def _login_attempt(ctx, form):
    """Response to a login form, or None to show the form again (wrong user or password)."""
    client = request.remote_addr
    wait = ctx.login_throttle.retry_after(client)
    if wait:
        ctx.logger.warning(f"Login refused for {client}: too many failed attempts.")
        flash(f'Too many failed attempts. Try again in {-(-wait // 60)} minute(s).', 'danger')
        return render_template('login.html', form=form), 429
    user = ctx.user_manager.verify_user(form.username.data, form.password.data)
    if user:
        ctx.login_throttle.success(client)
        return _logged_in(ctx, user)
    ctx.login_throttle.failure(client)
    flash('Login failed. Check your username and password.', 'danger')
    ctx.logger.warning(f"Login attempt failed for username: {form.username.data}")
    return None


def _registration_answer(ctx, form):
    """Flash the answer to a request of an account: the request is stored only if it is valid."""
    client = request.remote_addr
    callsign = clean_callsign(form.callsign.data)
    email = form.email.data.strip()
    if ctx.registration_throttle.retry_after(client):
        flash('Too many requests. Try again later.', 'danger')
    elif form.website.data:
        ctx.logger.warning(f"Registration from {client}: trap field filled.")
        flash(REQUEST_RECEIVED, 'success')   # nothing is stored
    elif not valid_callsign(callsign):
        flash('Enter a valid callsign, only letters and numbers.', 'danger')
    elif not valid_email(email):
        flash('Enter a valid email address.', 'danger')
    else:
        ctx.registration_throttle.failure(client)
        _store_registration(ctx, callsign, email)


def _store_registration(ctx, callsign, email):
    if ctx.user_manager.get_user_by_username(callsign):
        # same answer as a new request: nobody can find out which callsigns have an account
        ctx.logger.info(f"Registration request for existing user {callsign}.")
        flash(REQUEST_RECEIVED, 'success')
    elif ctx.registrations.add(callsign, email):
        ctx.logger.info(f"Registration request for {callsign}.")
        flash(REQUEST_RECEIVED, 'success')
    else:
        flash('Too many requests waiting. Try again later.', 'danger')


def _login_routes(app, ctx):
    @app.route('/login', methods=['GET', 'POST'])
    def login():
        form = LoginForm()
        if form.validate_on_submit():
            response = _login_attempt(ctx, form)
            if response is not None:
                return response
        return render_template('login.html', form=form)

    @app.route('/logout')
    @login_required
    def logout():
        logout_user()
        flash('You have been logged out.', 'info')
        return redirect(url_for('spots'))


def _registration_routes(app, ctx):
    @app.route('/register', methods=['GET', 'POST'])
    def register():
        """Request of an account: it has to be approved by an administrator (issue #35)."""
        if (ctx.cfg or {}).get('registration_enabled') is not True:
            flask.abort(404)
        form = RegisterForm()
        if form.validate_on_submit():
            _registration_answer(ctx, form)
            return redirect(url_for('register'))
        return render_template('register.html', form=form)


def _password_routes(app, ctx):
    @app.route('/change_password', methods=['GET', 'POST'])
    @login_required
    def change_password():
        form = ChangePasswordForm()
        form.current_username = current_user.username
        if form.validate_on_submit():
            if not ctx.user_manager.verify_user(current_user.username, form.old_password.data):
                flash('Old password is not correct.', 'danger')
                return render_template('change_password.html', form=form)
            success, message = ctx.user_manager.update_user_password(current_user.username, form.new_password.data)
            if success:
                flash('Password changed successfully! Please log in again with your new password.', 'success')
                logout_user()
                return redirect(url_for('login'))
            flash(f'Error changing password: {message}', 'danger')
            ctx.logger.error(f"Password change error for {current_user.username}: {message}")
        return render_template('change_password.html', form=form)


def register_routes(app, ctx):
    _login_routes(app, ctx)
    _registration_routes(app, ctx)
    _password_routes(app, ctx)
