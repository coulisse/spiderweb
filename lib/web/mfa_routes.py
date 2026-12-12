"""Two-step verification with an authenticator app (TOTP): login, activation and deactivation.

It is optional for each user: who turns it on has to enter, after the password (or after Google), the code of the app.
Recovery codes, shown once, are for who loses the phone; an administrator can also turn it off.
"""
import time

from flask import render_template, redirect, url_for, flash, request, session, make_response
from flask_login import login_required, current_user

from lib import totp
from lib.forms import MfaCodeForm
from lib.web.auth_routes import MFA_ATTEMPTS, MFA_SESSION, logged_in

SETUP_SESSION = "mfa_setup"      # the secret shown in the QR code, kept until the user confirms with a code
SETUP_SECONDS = 900


def _no_store(response):
    response = make_response(response)
    response.headers["Cache-Control"] = "no-store"
    return response


def _code_is_right(ctx, username, text):
    """True if the text is a right code of the app (not used before) or an unused recovery code; it is then used."""
    secret, last_step = ctx.user_manager.totp_state(username)
    if secret:
        step = totp.verify(secret, text, last_step)
        if step is not None and ctx.user_manager.use_totp_step(username, step):
            return True
    return ctx.user_manager.use_recovery_code(username, totp.hash_recovery_code(text))


def _pending_user(ctx):
    """The user who has passed the first step a few minutes ago."""
    pending = session.get(MFA_SESSION) or {}
    if not pending or pending.get("until", 0) < time.time():
        return None
    user = ctx.user_manager.get_user_by_username(pending.get("user", ""))
    return user if user and user.is_active and user.mfa else None


def _login_step(ctx, user, form):
    """Check the code of the second step; the response, or None to ask the code again."""
    client = request.remote_addr
    wait = max(ctx.login_throttle.retry_after(client), ctx.mfa_throttle.retry_after(user.username))
    if wait:
        flash(f'Too many failed attempts. Try again in {-(-wait // 60)} minute(s).', 'danger')
        return render_template('login_mfa.html', form=form), 429
    if _code_is_right(ctx, user.username, form.code.data):
        ctx.login_throttle.success(client)
        ctx.mfa_throttle.success(user.username)
        pending = session.pop(MFA_SESSION, None) or {}
        left = ctx.user_manager.recovery_codes_left(user.username)
        if len(form.code.data.strip()) > totp.DIGITS and left < totp.RECOVERY_CODES:
            ctx.logger.warning(f"{user.username} used a recovery code: {left} left.")
            flash(f'You used a recovery code: {left} left. Turn the verification off and on again to get new ones.', 'info')
        return logged_in(ctx, user, pending.get("next"))
    ctx.login_throttle.failure(client)
    ctx.mfa_throttle.failure(user.username)
    ctx.logger.warning(f"Two-step verification of {user.username}: wrong code.")
    pending = session[MFA_SESSION]
    pending["tries"] = pending.get("tries", 0) + 1
    session[MFA_SESSION] = pending
    if pending["tries"] >= MFA_ATTEMPTS:
        session.pop(MFA_SESSION, None)
        flash('Too many wrong codes. Log in again.', 'danger')
        return redirect(url_for('login'))
    flash('The code is not right. Try the next code of the app, or a recovery code.', 'danger')
    return None


def _check_password(ctx, form):
    """True if the user has no password or has entered the right one (for turning the verification on or off)."""
    if not current_user.has_password:
        return True
    client = request.remote_addr
    if ctx.login_throttle.retry_after(client):
        flash('Too many failed attempts. Try again later.', 'danger')
        return False
    if ctx.user_manager.verify_user(current_user.username, form.password.data or ""):
        return True
    ctx.login_throttle.failure(client)
    flash('The password is not right.', 'danger')
    return False


def _setup_page(ctx, form, secret):
    cfg = ctx.cfg or {}
    issuer = f"DX Cluster {cfg.get('mycallsign', '')}".strip()
    address = totp.uri(secret, current_user.username, issuer)
    return _no_store(render_template('mfa_setup.html', form=form, secret=secret, qr=totp.qr_svg(address),
                                     has_password=current_user.has_password))


def register_routes(app, ctx):
    @app.route('/login/mfa', methods=['GET', 'POST'])
    def login_mfa():
        user = _pending_user(ctx)
        if user is None:
            session.pop(MFA_SESSION, None)
            flash('Log in with your password or with Google first.', 'info')
            return redirect(url_for('login'))
        form = MfaCodeForm()
        if form.validate_on_submit():
            response = _login_step(ctx, user, form)
            if response is not None:
                return response
        return render_template('login_mfa.html', form=form)

    @app.route('/account/mfa/setup', methods=['GET', 'POST'])
    @login_required
    def mfa_setup():
        if current_user.mfa:
            return redirect(url_for('account'))
        pending = session.get(SETUP_SESSION) or {}
        if pending.get("until", 0) < time.time():     # the same secret until it is confirmed: a reload does not change it
            pending = {"secret": totp.new_secret(), "until": time.time() + SETUP_SECONDS}
            session[SETUP_SESSION] = pending
        form = MfaCodeForm()
        if request.method == 'POST' and form.validate_on_submit() and _check_password(ctx, form):
            step = totp.verify(pending["secret"], form.code.data)
            if step is None:
                flash('The code is not right: check that the time of the phone is correct and try the next code.', 'danger')
            else:
                codes = totp.new_recovery_codes()
                ctx.user_manager.enable_mfa(current_user.username, pending["secret"],
                                            [totp.hash_recovery_code(code) for code in codes], step)
                session.pop(SETUP_SESSION, None)
                ctx.logger.info(f"Two-step verification on for {current_user.username}.")
                return _no_store(render_template('mfa_recovery.html', codes=codes))
        return _setup_page(ctx, MfaCodeForm(formdata=None), pending["secret"])

    @app.route('/account/mfa/disable', methods=['POST'])
    @login_required
    def mfa_disable():
        form = MfaCodeForm()
        if not current_user.mfa:
            return redirect(url_for('account'))
        if form.validate_on_submit() and _check_password(ctx, form):
            client = request.remote_addr
            if max(ctx.login_throttle.retry_after(client), ctx.mfa_throttle.retry_after(current_user.username)):
                flash('Too many failed attempts. Try again later.', 'danger')
            elif _code_is_right(ctx, current_user.username, form.code.data):
                ctx.user_manager.disable_mfa(current_user.username)
                ctx.logger.info(f"Two-step verification off for {current_user.username}.")
                flash('Two-step verification turned off.', 'success')
            else:
                ctx.login_throttle.failure(client)
                ctx.mfa_throttle.failure(current_user.username)
                flash('The code is not right.', 'danger')
        else:
            flash('Enter the code of the app (or a recovery code)' + (' and your password.' if current_user.has_password else '.'), 'danger')
        return redirect(url_for('account'))
