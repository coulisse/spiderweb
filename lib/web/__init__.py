"""Creation of the Flask application."""
import datetime
import os
import re

import flask
from flask import request, redirect, url_for, flash
from markupsafe import Markup, escape
from flask_login import LoginManager, current_user
from flask_minify import minify
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

import lib.constants as CONST
from lib.appconfig import AppConfig
from lib.backgroundtaskmanager import BackgroundTaskManager
from lib.bandplan import BandPlan
from lib.datamanager import DataManager
from lib import password_policy
from lib.login_throttle import LoginThrottle
from lib.session import SessionInterface
from lib.settings import google_login_available, google_login_enabled, registration_mode, spot_send_enabled
from lib.user_manager import UserManager, password_change_required
from lib.web import admin_routes, api_routes, auth_routes, google_routes, mfa_routes, pages_routes, spot_routes
from lib.web.context import AppContext
from lib.web.helpers import get_nonce
from lib.web.security import register_security_headers
from lib.web.sessions import setup_sessions


def create_app(logger, config=None, data_manager=None, background_tasks=None, user_manager=None,
               secret_key=None, bandplan=True):
    """Builds the application. The services can be given (tests); by default the real ones are created."""
    app = flask.Flask("webapp", root_path=_root_path())
    config = config or AppConfig(logger)
    data_manager = data_manager or DataManager(logger, config)
    background_tasks = background_tasks or BackgroundTaskManager(logger, data_manager, config)
    ctx = AppContext(
        logger, config, data_manager, background_tasks,
        user_manager or UserManager(),
        login_throttle=LoginThrottle(),
        registration_throttle=LoginThrottle(max_failures=3, window=3600),  # 3 requests per hour from an address
    )
    app.extensions["spiderweb"] = ctx
    # behind reverse proxies the address and the protocol of the visitor come from the X-Forwarded-* headers;
    # they are trusted only for the number of proxies declared in the configuration (proxy_hops)
    hops = (config.cfg or {}).get("proxy_hops", 0)
    if isinstance(hops, int) and hops > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops)
        ctx.behind_proxy = True

    setup_sessions(app, ctx, secret_key)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict")
    # "Secure" only over https, so that the site can also be used with plain http
    # the return from Google is a navigation from another site: the cookie of the session must be sent, so
    # SameSite is Lax (not Strict) when the login with Google is enabled
    app.session_interface = SessionInterface(lambda: "Lax" if google_login_enabled(ctx.cfg) else "Strict")
    _read_version(app, logger)
    csrf = CSRFProtect(app)
    _setup_templates(app, ctx)
    _setup_login(app, ctx)
    if bandplan:
        _create_bandplan(ctx)

    auth_routes.register_routes(app, ctx)
    google_routes.register_routes(app, ctx)
    mfa_routes.register_routes(app, ctx)
    spot_routes.register_routes(app, ctx)
    admin_routes.register_routes(app, ctx)
    pages_routes.register_routes(app, ctx)
    api_routes.register_routes(app, ctx, csrf)
    register_security_headers(app)
    return app


def code_spans(text):
    """Text with `words` between backticks shown in <code>; everything else is escaped."""
    return Markup(re.sub(r"`([^`]+)`", r"<code>\1</code>", str(escape(text))))


def _root_path():
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _read_version(app, logger):
    try:
        with open(CONST.VERSION_FILE, "r") as version_file:
            app.config["VERSION"] = version_file.read().strip()
    except Exception as e:
        logger.error(f"Error reading version file: {e}")
        app.config["VERSION"] = "Unknown"
    logger.info(f"Version: {app.config['VERSION']}")


def _setup_templates(app, ctx):
    if app.config.get("DEBUG"):
        minify(app=app, html=False, js=False, cssless=False)
    else:
        minify(app=app, html=True, js=True, cssless=False)
    app.jinja_env.trim_blocks = True
    app.jinja_env.lstrip_blocks = True
    app.jinja_env.filters['timestamp_utc'] = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%d %H:%M')

    app.jinja_env.filters['code_spans'] = code_spans

    @app.context_processor
    def inject_site_data():
        cfg = ctx.cfg or {}
        # the common data of every page (menu, footer): a page that does not pass them still has the menu
        return {**(ctx.page_context() or {}),
                "mycallsign": cfg.get("mycallsign", ""),
                "password_policy": password_policy.page_policy(),
                "registration_enabled": registration_mode(cfg) != "off",
                "registration_mode": registration_mode(cfg),
                "spot_send_enabled": spot_send_enabled(cfg),
                "google_login_available": google_login_available(cfg, request),
                "inline_script_nonce": get_nonce()}


def _setup_login(app, ctx):
    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'login'
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "info"

    @login_manager.user_loader
    def load_user(user_id):
        return ctx.user_manager.get_user_by_id(user_id)

    ctx.user_manager.ensure_admin(CONST.DEFAULT_ADMIN_USERNAME, CONST.DEFAULT_ADMIN_PASSWORD)
    ctx.user_manager.apply_admin_password_from_environment(CONST.DEFAULT_ADMIN_USERNAME, ctx.logger)

    @app.before_request
    def force_password_change():
        if password_change_required(current_user, request.endpoint):
            flash('You must change your password before using the administration.', 'danger')
            return redirect(url_for('change_password'))


def _create_bandplan(ctx):
    try:
        bp = BandPlan(ctx.logger, ctx.data_manager.band_frequencies, ctx.data_manager.modes_frequencies,
                      'static/images/icons/icon-512x512-transparent.png')
        bp.create(CONST.BANDPLAN)
    except Exception as e:
        ctx.logger.error(f"Bandplan not created: {e}")
