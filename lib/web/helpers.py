"""Small helpers shared by the routes."""
import functools
import json
import secrets

import flask
from flask import flash, redirect, url_for
from flask_login import current_user

MAX_CALLSIGN_LENGTH = 30
MAX_CONTINENT_LENGTH = 10


def json_response(data, status=200):
    """JSON with the right content type (the keys keep their order: the charts rely on it)."""
    return flask.Response(json.dumps(data), status=status, mimetype="application/json")


def json_or_204(data):
    """The data as JSON, or "no content" when there is nothing to show."""
    if data is None or len(data) == 0:
        return flask.Response(status=204)
    return json_response(data)


def json_error(message, status):
    return json_response({"error": message}, status)


def get_nonce():
    """Nonce of the inline scripts of the current request (it is also the one sent in the CSP header)."""
    if "csp_nonce" not in flask.g:
        flask.g.csp_nonce = secrets.token_hex()
    return flask.g.csp_nonce


def admin_required(view):
    """To be used under @login_required: only the administrators can open the page."""
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        if current_user.profile != 'admin':
            flask.current_app.logger.warning("Unauthorized access to %s by user: %s", flask.request.path, current_user.username)
            flash('You do not have permission to perform this action.', 'danger')
            return redirect(url_for('spots'))
        return view(*args, **kwargs)
    return wrapper
