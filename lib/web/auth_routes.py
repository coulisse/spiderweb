"""Login, logout, password change and request of an account."""
import time
from urllib.parse import urlparse

import flask
from flask import render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, login_required, current_user

import lib.constants as CONST
from lib import env_config
from lib.forms import LoginForm, ChangePasswordForm, RegisterForm
from lib.callsign import clean_callsign, known_prefix, valid_callsign, valid_email
from lib.settings import MAX_PENDING, registration_mode
from lib.user_manager import ACTIVE, PENDING
from lib.util import is_local_path

WAITING = 'Request received. An administrator will approve your account: you can log in after the approval.'
CREATED = 'Account created. You can log in now.'


def _safe_next(target):
    """The page to go to after the login: the requested one only if it is a path of this site."""
    # the urlparse test is the one CodeQL knows as a guard of the redirect; is_local_path covers what it misses
    if target and is_local_path(target):
        checked = target.replace("\\", "")     # no effect after is_local_path, but CodeQL asks for it
        parsed = urlparse(checked)
        if not parsed.netloc and not parsed.scheme:
            return checked
    return url_for('spots')


def logged_in(ctx, user, next_page=None):
    login_user(user)
    ctx.logger.info(f"User {user.username} logged in successfully.")
    flash(f'Logged in as {user.username}.', 'success')
    if user.must_change_password:
        return redirect(url_for('change_password'))
    next_page = next_page or request.args.get('next')
    return redirect(_safe_next(next_page))


MFA_SESSION = "mfa_pending"     # who has passed the first step (password or Google) and has to enter the code
MFA_SECONDS = 300
MFA_ATTEMPTS = 5


def second_step(ctx, user, next_page=None):
    """The first step is right but the user has the two-step verification: ask the code of the app."""
    session[MFA_SESSION] = {"user": user.username, "until": time.time() + MFA_SECONDS, "tries": 0,
                            "next": next_page if is_local_path(next_page) else None}
    return redirect(url_for('login_mfa'))


def _login_attempt(ctx, form):
    """Response to a login form, or None to show the form again (wrong user or password)."""
    client = request.remote_addr
    wait = ctx.login_throttle.retry_after(client)
    if wait:
        ctx.logger.warning(f"Login refused for {client}: too many failed attempts.")
        flash(f'Too many failed attempts. Try again in {-(-wait // 60)} minute(s).', 'danger')
        return render_template('login.html', form=form), 429
    user = ctx.user_manager.verify_user(form.username.data, form.password.data)
    if user and not user.is_active:
        # the password is right, the registration is not approved yet
        flash('Your registration is waiting for the approval of an administrator.', 'info')
        return None
    if user:
        if user.mfa:      # the failures of the address are cleared only after the code
            return second_step(ctx, user, request.args.get('next'))
        ctx.login_throttle.success(client)
        return logged_in(ctx, user)
    ctx.login_throttle.failure(client)
    flash('Login failed. Check your username and password.', 'danger')
    ctx.logger.warning(f"Login attempt failed for username: {form.username.data}")
    return None


def callsign_problem(ctx, callsign):
    """Why a callsign cannot be registered, or None."""
    if not valid_callsign(callsign):
        return 'Enter a valid callsign: letters and numbers, for example IU1BOW (without /P or other suffixes).'
    if not known_prefix(getattr(ctx.data_manager, 'pfxt', None), callsign):
        return 'The prefix of this callsign is not known.'
    if ctx.user_manager.get_user_by_username(callsign):
        return 'This callsign is already registered or waiting for approval.'
    return None


def new_account_status(ctx):
    """Status of a new registration: ACTIVE if registration_mode is open, else it waits for an administrator."""
    return ACTIVE if registration_mode(ctx.cfg) == 'open' else PENDING


def _registration_created(ctx, form):
    """Create the account of a registration form. True if it has been created, else an error is shown."""
    client = request.remote_addr
    callsign = clean_callsign(form.callsign.data)
    email = (form.email.data or '').strip()
    if ctx.registration_throttle.retry_after(client):
        flash('Too many requests. Try again later.', 'danger')
        return False
    problem = callsign_problem(ctx, callsign)
    if problem:
        flash(problem, 'danger')
        return False
    if email and not valid_email(email):
        flash('Enter a valid email address.', 'danger')
        return False
    status = new_account_status(ctx)
    if status == PENDING and ctx.user_manager.count_pending() >= MAX_PENDING:
        flash('Too many requests waiting. Try again later.', 'danger')
        return False
    ctx.registration_throttle.failure(client)    # every request counts for the limit of the address
    success, _ = ctx.user_manager.add_user(callsign, form.password.data, 'user', status=status,
                                           callsign=callsign, email=email or None)
    if not success:
        flash('This callsign is already registered or waiting for approval.', 'danger')
        return False
    ctx.logger.info(f"Registration of {callsign}: {status}.")
    return True


def _registration_answer(ctx, form):
    """Answer to a registration form: the account is created only if everything is valid."""
    if form.website.data:   # trap for robots: nothing is stored, the answer is the usual one
        ctx.logger.warning(f"Registration from {request.remote_addr}: trap field filled.")
        flash(WAITING, 'info')
        return redirect(url_for('login'))
    if not _registration_created(ctx, form):
        return render_template('register.html', form=form)
    flash(CREATED if new_account_status(ctx) == ACTIVE else WAITING, 'success' if new_account_status(ctx) == ACTIVE else 'info')
    return redirect(url_for('login'))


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
        """Self registration: the callsign is the username (issue #35). Off, approved by an administrator, or open."""
        if registration_mode(ctx.cfg) == 'off':
            flask.abort(404)
        form = RegisterForm()
        if form.validate_on_submit():
            return _registration_answer(ctx, form)
        return render_template('register.html', form=form)


def _password_routes(app, ctx):
    @app.route('/change_password', methods=['GET', 'POST'])
    @login_required
    def change_password():
        if current_user.username == CONST.DEFAULT_ADMIN_USERNAME and env_config.admin_password() is not None:
            flash(f'The password of {current_user.username} is set by the environment: it cannot be changed here.', 'info')
            return redirect(url_for('spots'))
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
