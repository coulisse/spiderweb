"""The services shared by the routes, and what the pages have in common."""
import json

from flask import render_template, request, current_app

import lib.constants as CONST
from lib import config_form, env_config
from lib.config_schema import mask_secrets
from lib.forms import UserForm
from lib.settings import PENDING_DAYS
from lib.login_throttle import LoginThrottle
from lib.spot_send import SpotLimiter, send_to_cluster
from lib.web.openapi import build_spec


class AppContext:
    """Configuration, data and users of the application. The routes receive it when they are registered."""

    def __init__(self, logger, config, data_manager, background_tasks, user_manager,
                 login_throttle, registration_throttle):
        self.logger = logger
        self.config = config
        self.data_manager = data_manager
        self.background_tasks = background_tasks
        self.user_manager = user_manager
        self.login_throttle = login_throttle
        self.mfa_throttle = LoginThrottle(max_failures=10)    # wrong codes of each user, from any address
        self.registration_throttle = registration_throttle
        self.spot_limiter = SpotLimiter()
        self.send_spot = send_to_cluster   # replaced by the tests
        self.behind_proxy = False  # the proxies are declared in the configuration: remote_addr is the visitor

    @property
    def cfg(self):
        return self.config.cfg

    def page_context(self):
        """What every page of the site needs (menu, footer, ...); None if the configuration is not loaded."""
        cfg = self.cfg
        if cfg is None:
            return None
        return {
            "mycallsign": cfg["mycallsign"],
            "telnet": f"{cfg['telnet']['telnet_host']}:{cfg['telnet']['telnet_port']}",
            "mail": cfg["mail"],
            "menu_list": cfg["menu"]["menu_list"],
            "visits": len(self.data_manager.visits),
        }

    def render_page(self, template, name, **extra):
        """Renders a page of the site with the common context; an error page if there is no configuration."""
        page = self.page_context()
        if page is None:
            return render_template("error.html", message=f"Configuration not loaded for {name}. Please check the server logs."), 503
        page.update(extra)
        return render_template(template, **page)

    def render_admin(self, form=None, problems=None, others=None):
        """The administration page, with the registrations that wait for an approval.

        After a form with errors, the form, its problems and the other errors are shown again."""
        cfg = self.cfg
        problems = problems or {}
        self.user_manager.purge_pending(PENDING_DAYS * 86400)
        return render_template('admin.html',
                               config_sections=config_form.sections(cfg or {}, form, problems, env_config.locked_keys()),
                               menu_rows=config_form.posted_menu_rows(form) if form is not None else config_form.menu_rows(cfg or {}),
                               menu_problems={k: v for k, v in problems.items() if k.startswith("menu.")},
                               config_errors=others or [],
                               max_menu_rows=config_form.MAX_MENU_ROWS,
                               users=self.user_manager.get_all_users(),
                               add_user_form=UserForm(),
                               registrations=self.user_manager.pending_users(),
                               menu_list=cfg["menu"]["menu_list"] if cfg else [],
                               cfg=json.dumps(mask_secrets(cfg) if cfg else cfg, indent=2),
                               admin_password_locked=env_config.admin_password() is not None,
                               admin_username=CONST.DEFAULT_ADMIN_USERNAME,
                               visits=len(self.data_manager.visits))

    def openapi_spec(self):
        """OpenAPI description of the JSON routes, with the bands, modes and continents of this site."""
        data = self.data_manager
        title = "Spiderweb API" + (f" of {self.cfg['mycallsign']}" if self.cfg else "")
        return build_spec(
            current_app.config["VERSION"], title, request.host_url.rstrip("/"),
            bands=[b["id"] for b in data.band_frequencies.get("bands", [])],
            modes=[m["id"] for m in data.modes_frequencies.get("modes", [])],
            continents=[c["id"] for c in data.continents_cq.get("continents", [])])
