"""Page to send a spot to the DX cluster (only for the users who are logged in, and only if the sysop enables it)."""
import flask
from flask import render_template, redirect, url_for, flash
from flask_login import login_required, current_user

from lib.forms import SpotForm
from lib.settings import spot_send_as_user, spot_send_enabled
from lib.spot_send import MAX_COMMENT, PASSWORD_REFUSED, check_cluster_password, check_spot, spotter_callsign


def _bands(ctx):
    return ctx.data_manager.band_frequencies.get("bands", [])


def _page(ctx, form, spotter):
    return render_template('spot.html', form=form, spotter=spotter, max_comment=MAX_COMMENT,
                           bands=_bands(ctx), as_user=spot_send_as_user(ctx.cfg),
                           has_saved_password=bool(spot_send_as_user(ctx.cfg)
                                                   and ctx.user_manager.cluster_password(current_user.username)))


def _telnet_settings(ctx):
    telnet = (ctx.cfg or {}).get("telnet") or {}
    return telnet if all(telnet.get(key) for key in ("telnet_host", "telnet_port", "telnet_user")) else None


def _send(ctx, form, spotter):
    """Check the spot and send it. Return True if the cluster has accepted it."""
    command, errors = check_spot(form.dx_call.data, form.frequency.data, form.comment.data, _bands(ctx))
    login = None
    typed = None            # a password typed now: it is saved after the cluster has accepted it
    saved = False           # the password of the cluster is the one saved for the user
    if spot_send_as_user(ctx.cfg):      # the spot is sent with a login of the user on the cluster
        if form.dx_forget.data:
            ctx.user_manager.forget_cluster_password(current_user.username)
        password = form.dx_password.data or None     # only who has a password on the cluster has one to type
        if password:
            typed = password
            problem = check_cluster_password(password)
            if problem:
                errors = {**errors, "dx_password": problem}
        else:
            password = ctx.user_manager.cluster_password(current_user.username)
            saved = bool(password)
        login = (spotter, password)
    form.dx_password.data = ""          # the password is never shown again in the page
    if errors:
        for name, message in errors.items():      # the wrong fields are marked in the page
            getattr(form, name).errors = [message]
        return False
    spot = command.split(" ", 3)[1:3]    # frequency and callsign: the same spot is not sent twice in a row
    problem = ctx.spot_limiter.check(current_user.username, tuple(spot))
    if problem:
        flash(problem, 'danger')
        return False
    telnet = _telnet_settings(ctx)
    if telnet is None:
        flash('The cluster connection is not configured.', 'danger')
        return False
    ctx.spot_limiter.record(current_user.username, tuple(spot))
    try:
        accepted, reply = ctx.send_spot(telnet, command, login)
    except Exception as e:     # not reachable, timeout, the cluster closed the connection...
        ctx.logger.error(f"Spot not sent: {type(e).__name__}: {e}")
        flash('The cluster is not reachable now. The spot was not sent.', 'danger')
        return False
    ctx.logger.info(f"Spot by {current_user.username}: {command!r}, answer: {reply!r}")
    if reply == PASSWORD_REFUSED and (typed or saved):     # a wrong password is not kept
        ctx.user_manager.forget_cluster_password(current_user.username)
        reply = PASSWORD_REFUSED + " Enter it again."
    elif typed and accepted:       # the cluster took the spot: the password is right
        ctx.user_manager.set_cluster_password(current_user.username, typed)
    if accepted:
        flash('Spot sent to the cluster.' + (f' Answer: {reply}' if reply else ''), 'success')
    else:
        flash(f'The cluster did not accept the spot: {reply}', 'danger')
    return accepted


def register_routes(app, ctx):
    @app.route('/spot', methods=['GET', 'POST'])
    @login_required
    def spot_form():
        if not spot_send_enabled(ctx.cfg):
            flask.abort(404)
        spotter = spotter_callsign(current_user)
        form = SpotForm()
        if spotter is None:
            flash('To send spots your username must be your callsign.', 'danger')
        elif form.validate_on_submit() and _send(ctx, form, spotter):
            return redirect(url_for('spot_form'))
        return _page(ctx, form, spotter)
