"""Login and registration with a Google account (OpenID Connect), and the page of the account.

It is optional: without the section google_login of the configuration (or with enabled false) these
routes answer 404 and Google is never contacted. The address of return is built from the address the
visitor is using, so it works with any domain; it must be registered in the Google application.
"""
import time

import flask
from flask import render_template, redirect, url_for, flash, request, session, abort
from flask_login import login_user, login_required, current_user

from lib.callsign import clean_callsign
from lib.forms import CallsignForm, PasswordOnlyForm, SetPasswordForm
from lib.settings import MAX_PENDING, google_login, google_login_enabled, registration_mode
from lib.user_manager import ACTIVE, PENDING
from lib.util import is_local_path
from lib.web.auth_routes import MFA_SECONDS, MFA_SESSION, WAITING, CREATED, callsign_problem, logged_in, new_account_status

PROVIDER = "google"
DISCOVERY = "https://accounts.google.com/.well-known/openid-configuration"
PENDING_SESSION = "google_registration"   # who has come back from Google and has to enter the callsign
INTENT = "google_intent"
MFA_INTENTS = ("mfa_login", "mfa_on", "mfa_off")
PASSWORD_SESSION = "mfa_password_pending"   # who has come back from Google and has the two-step verification


def _client(ctx):
    """The OAuth client of Google for the current configuration. Authlib is loaded only here."""
    factory = getattr(ctx, "google_client_factory", None)
    if factory:
        return factory()
    from authlib.integrations.flask_client import OAuth
    section = google_login(ctx.cfg)
    key = (section.get("client_id"), section.get("client_secret"))
    cached = getattr(ctx, "_google_oauth", None)
    if cached is None or cached[0] != key:
        oauth = OAuth(flask.current_app)
        oauth.register(name=PROVIDER, client_id=key[0], client_secret=key[1], server_metadata_url=DISCOVERY,
                       client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"})
        ctx._google_oauth = cached = (key, oauth)
    return cached[1].create_client(PROVIDER)


def _start(ctx, intent, **extra):
    """Send the visitor to Google; if Google cannot be reached the login page tells it."""
    session[INTENT] = intent
    try:
        return _client(ctx).authorize_redirect(_return_address(ctx), **extra)
    except Exception as e:
        ctx.logger.error(f"Google not reachable: {type(e).__name__}: {e}")
        flash('Google is not reachable now. Try again later.', 'danger')
        return redirect(url_for('login'))


def _return_address(ctx):
    configured = google_login(ctx.cfg).get("redirect_uri")
    return configured or url_for("google_callback", _external=True)


def _identity(token):
    """(subject, email, name) of a Google account, only if Google says that the email is verified."""
    info = (token or {}).get("userinfo") or {}
    if not info.get("sub") or info.get("email_verified") is not True or not info.get("email"):
        return None
    return str(info["sub"]), info["email"], info.get("name") or ""


def _enabled_or_404(ctx):
    if not google_login_enabled(ctx.cfg):
        abort(404)


def _signed_in(ctx, user, next_page=None):
    login_user(user)
    ctx.logger.info(f"User {user.username} logged in with Google.")
    flash('Login successful!', 'success')
    return redirect(next_page if is_local_path(next_page) else url_for('spots'))


def _complete_registration(ctx, identity, form):
    """Create the account of who has come back from Google; the callsign is the username."""
    subject, email, _ = identity
    callsign = clean_callsign(form.callsign.data)
    client = request.remote_addr
    if ctx.registration_throttle.retry_after(client):
        flash('Too many requests. Try again later.', 'danger')
        return None
    problem = callsign_problem(ctx, callsign)
    if problem:
        flash(problem, 'danger')
        return None
    status = new_account_status(ctx)
    if status == PENDING and ctx.user_manager.count_pending() >= MAX_PENDING:
        flash('Too many requests waiting. Try again later.', 'danger')
        return None
    ctx.registration_throttle.failure(client)
    # no password: the user enters only with Google (a password can be added later)
    success, _ = ctx.user_manager.add_user(callsign, None, 'user', status=status, callsign=callsign,
                                           email=email if status == PENDING else None, source=PROVIDER)
    if not success:
        flash('This callsign is already registered or waiting for approval.', 'danger')
        return None
    if not ctx.user_manager.link_identity(callsign, PROVIDER, subject):   # linked to somebody in the meantime
        ctx.user_manager.delete_user(callsign)
        flash('This Google account is already linked to another user.', 'danger')
        return None
    ctx.logger.info(f"Registration of {callsign} with Google: {status}.")
    session.pop(PENDING_SESSION, None)
    return status


def _login_routes(app, ctx):
    @app.route('/auth/google/login')
    def google_login_start():
        _enabled_or_404(ctx)
        session["google_next"] = request.args.get("next") if is_local_path(request.args.get("next")) else None
        return _start(ctx, "login")

    @app.route('/auth/google/link', methods=['POST'])
    @login_required
    def google_link_start():
        _enabled_or_404(ctx)
        return _start(ctx, "link")

    @app.route('/auth/google/callback')
    def google_callback():
        _enabled_or_404(ctx)
        intent = session.pop(INTENT, None)
        next_page = session.pop("google_next", None)
        try:
            identity = _identity(_client(ctx).authorize_access_token())
        except Exception as e:   # state or code not valid, Google not reachable...
            ctx.logger.warning(f"Login with Google failed: {type(e).__name__}")
            flash('The login with Google did not work. Try again.', 'danger')
            session.pop(MFA_SESSION, None)
            return redirect(url_for('account' if current_user.is_authenticated else 'login'))
        if identity is None:
            flash('Google did not give a verified email address.', 'danger')
            return redirect(url_for('login'))
        if intent in MFA_INTENTS:
            return _mfa_callback(ctx, intent, identity)
        if intent == "link" and current_user.is_authenticated:
            return _link(ctx, identity)
        return _sign_in(ctx, identity, next_page)


def _link(ctx, identity):
    owner = ctx.user_manager.get_user_by_identity(PROVIDER, identity[0])
    if owner and owner.username != current_user.username:
        flash('This Google account is already linked to another user.', 'danger')
    elif owner or ctx.user_manager.link_identity(current_user.username, PROVIDER, identity[0]):
        ctx.logger.info(f"Google account linked to {current_user.username}.")
        flash('Google account linked.', 'success')
    return redirect(url_for('account'))


def _sign_in(ctx, identity, next_page):
    user = ctx.user_manager.get_user_by_identity(PROVIDER, identity[0])
    if user is None:
        if registration_mode(ctx.cfg) == 'off':
            flash('No account is linked to this Google account, and the registration is closed.', 'danger')
            return redirect(url_for('login'))
        session[PENDING_SESSION] = list(identity)    # the callsign is asked before creating anything
        return redirect(url_for('google_callsign'))
    if not user.is_active:
        flash('Your registration is waiting for the approval of an administrator.', 'info')
        return redirect(url_for('login'))
    if user.mfa and user.has_password:
        # two steps: Google is the first, the password is the second
        session[PASSWORD_SESSION] = {"user": user.username, "until": time.time() + MFA_SECONDS, "next": next_page}
        return redirect(url_for('login_password'))
    return _signed_in(ctx, user, next_page)


def _registration_routes(app, ctx):
    @app.route('/auth/google/callsign', methods=['GET', 'POST'])
    def google_callsign():
        _enabled_or_404(ctx)
        identity = session.get(PENDING_SESSION)
        if not identity or registration_mode(ctx.cfg) == 'off':
            return redirect(url_for('login'))
        form = CallsignForm()
        if form.validate_on_submit():
            if form.website.data:   # trap for robots
                session.pop(PENDING_SESSION, None)
                flash(WAITING, 'info')
                return redirect(url_for('login'))
            status = _complete_registration(ctx, identity, form)
            if status == ACTIVE:
                flash(CREATED, 'success')
                return _signed_in(ctx, ctx.user_manager.get_user_by_username(clean_callsign(form.callsign.data)))
            if status:
                flash(WAITING, 'info')
                return redirect(url_for('login'))
        return render_template('google_callsign.html', form=form, email=identity[1])


def _account_routes(app, ctx):
    @app.route('/account')
    @login_required
    def account():
        linked = ctx.user_manager.has_identity(current_user.username, PROVIDER)
        form = SetPasswordForm()
        form.current_username = current_user.username
        return render_template('account.html', linked=linked, has_password=current_user.has_password,
                               google_enabled=google_login_enabled(ctx.cfg), form=form,
                               mfa=current_user.mfa)

    @app.route('/account/password', methods=['POST'])
    @login_required
    def account_set_password():
        """Who has registered with Google can add a password (it is also needed to unlink the Google account)."""
        form = SetPasswordForm()
        form.current_username = current_user.username
        if current_user.has_password:
            flash('Use "Change password" to change your password.', 'danger')
        elif form.validate_on_submit():
            ctx.user_manager.update_user_password(current_user.username, form.password.data)
            flash('Password set. Log in again with it when you need.', 'success')
            login_user(ctx.user_manager.get_user_by_username(current_user.username))   # the session follows the password
        else:
            for error in form.password.errors + form.confirm_password.errors:
                flash(error, 'danger')
        return redirect(url_for('account'))

    @app.route('/auth/google/unlink', methods=['POST'])
    @login_required
    def google_unlink():
        if not current_user.has_password:
            flash('Without a password you could not log in any more: set a password first.', 'danger')
        elif current_user.mfa:
            flash('Turn off the two-step verification first: it uses the linked Google account.', 'danger')
        elif ctx.user_manager.unlink_identity(current_user.username, PROVIDER):
            flash('Google account unlinked.', 'success')
        return redirect(url_for('account'))


def _pending_user(ctx):
    """The user who has entered the right password a few minutes ago and has to confirm with Google."""
    pending = session.get(MFA_SESSION) or {}
    if not pending or pending.get("until", 0) < time.time():
        return None
    user = ctx.user_manager.get_user_by_username(pending.get("user", ""))
    return user if user and user.is_active and user.mfa else None


def _mfa_callback(ctx, intent, identity):
    """Google has authenticated somebody for the two-step verification: it must be the linked account."""
    owner = ctx.user_manager.get_user_by_identity(PROVIDER, identity[0])
    if intent == "mfa_login":
        pending = _pending_user(ctx)
        next_page = (session.pop(MFA_SESSION, None) or {}).get("next")   # one attempt for each password
        if pending is None:
            flash('The time to confirm with Google is over. Log in again.', 'danger')
        elif owner is None or owner.username != pending.username:
            ctx.logger.warning(f"Two-step verification of {pending.username}: wrong Google account.")
            flash('This is not the Google account linked to your user. Log in again.', 'danger')
        else:
            return logged_in(ctx, pending, next_page)
        return redirect(url_for('login'))
    if not current_user.is_authenticated or owner is None or owner.username != current_user.username:
        flash('This is not the Google account linked to your user.', 'danger')
    else:
        enabled = intent == "mfa_on"
        ctx.user_manager.set_mfa(current_user.username, enabled)
        ctx.logger.info(f"Two-step verification {'on' if enabled else 'off'} for {current_user.username}.")
        flash('Two-step verification turned on.' if enabled else 'Two-step verification turned off.', 'success')
    return redirect(url_for('account'))


def _password_pending(ctx):
    """The user who has come back from Google a few minutes ago and has to enter the password."""
    pending = session.get(PASSWORD_SESSION) or {}
    if not pending or pending.get("until", 0) < time.time():
        return None
    user = ctx.user_manager.get_user_by_username(pending.get("user", ""))
    return user if user and user.is_active and user.mfa and user.has_password else None


def _password_step(ctx, user, form):
    """Check the password of the second step; return the response, or None to ask it again."""
    client = request.remote_addr
    wait = ctx.login_throttle.retry_after(client)
    if wait:
        flash(f'Too many failed attempts. Try again in {-(-wait // 60)} minute(s).', 'danger')
        return render_template('login_password.html', form=form), 429
    if ctx.user_manager.verify_user(user.username, form.password.data):
        ctx.login_throttle.success(client)
        next_page = (session.pop(PASSWORD_SESSION, None) or {}).get("next")
        return logged_in(ctx, user, next_page)
    ctx.login_throttle.failure(client)
    ctx.logger.warning(f"Two-step verification of {user.username}: wrong password after Google.")
    flash('The password is not right.', 'danger')
    return None


def _mfa_routes(app, ctx):
    @app.route('/login/password', methods=['GET', 'POST'])
    def login_password():
        """Second step of who logs in with Google and has the two-step verification: the password."""
        _enabled_or_404(ctx)
        user = _password_pending(ctx)
        if user is None:
            session.pop(PASSWORD_SESSION, None)
            flash('Log in with Google first.', 'info')
            return redirect(url_for('login'))
        form = PasswordOnlyForm()
        if form.validate_on_submit():
            response = _password_step(ctx, user, form)
            if response is not None:
                return response
        return render_template('login_password.html', form=form)

    @app.route('/login/mfa')
    def login_mfa():
        _enabled_or_404(ctx)
        if _pending_user(ctx) is None:
            flash('Log in with your username and password first.', 'info')
            return redirect(url_for('login'))
        return render_template('login_mfa.html')

    @app.route('/login/mfa/start', methods=['POST'])
    def login_mfa_start():
        _enabled_or_404(ctx)
        if _pending_user(ctx) is None:
            return redirect(url_for('login'))
        return _start(ctx, "mfa_login", prompt="select_account")

    @app.route('/account/mfa/<action>', methods=['POST'])
    @login_required
    def account_mfa(action):
        """Turn on or off the two-step verification: Google must confirm that it is the linked account."""
        _enabled_or_404(ctx)
        if action not in ("on", "off"):
            abort(404)
        if action == "on" and not (current_user.has_password and ctx.user_manager.has_identity(current_user.username, PROVIDER)):
            flash('To turn it on you need a password and a linked Google account.', 'danger')
            return redirect(url_for('account'))
        return _start(ctx, "mfa_" + action, prompt="select_account")


def register_routes(app, ctx):
    _mfa_routes(app, ctx)
    _login_routes(app, ctx)
    _registration_routes(app, ctx)
    _account_routes(app, ctx)
