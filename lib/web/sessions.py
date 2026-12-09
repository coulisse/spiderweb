"""Lifetime of the sessions and rotation of the secret keys."""
import datetime
import time

import lib.constants as CONST
from lib.secret_key import KeyRing

CHECK_EVERY = 600  # seconds between two checks of the age of the keys


def session_hours(cfg):
    hours = (cfg or {}).get("session_hours", CONST.DEFAULT_SESSION_HOURS)
    return hours if isinstance(hours, int) and not isinstance(hours, bool) and hours > 0 else CONST.DEFAULT_SESSION_HOURS


def setup_sessions(app, ctx, secret_key=None):
    """Secret keys and lifetime of the sessions. A given secret_key (tests) is fixed, without rotation."""
    keyring = None if secret_key else KeyRing(CONST.SECRET_KEY_FILE)
    app.config["SECRET_KEY"] = secret_key or keyring.current
    app.config["SECRET_KEY_FALLBACKS"] = keyring.fallbacks if keyring else []
    last_check = [time.monotonic()]

    @app.before_request
    def apply_session_settings():
        # a session is valid for session_hours from the login (the signature carries its date)
        lifetime = datetime.timedelta(hours=session_hours(ctx.cfg))
        app.config["PERMANENT_SESSION_LIFETIME"] = lifetime
        if keyring and time.monotonic() - last_check[0] >= CHECK_EVERY:
            last_check[0] = time.monotonic()
            if keyring.rotate_if_due(lifetime.total_seconds()):
                ctx.logger.info("Secret keys rotated: %d key(s) in use", len(keyring.keys))
                app.config["SECRET_KEY"] = keyring.current
                app.config["SECRET_KEY_FALLBACKS"] = keyring.fallbacks

    app.extensions["spiderweb_keyring"] = keyring
    return keyring
