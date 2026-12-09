"""The services shared by the routes, and what the pages have in common."""
import json

from flask import render_template, request, current_app

from lib.config_schema import mask_secrets
from lib.forms import UserForm
from lib.web.openapi import build_spec


class AppContext:
    """Configuration, data and users of the application. The routes receive it when they are registered."""

    def __init__(self, logger, config, data_manager, background_tasks, user_manager, registrations,
                 login_throttle, registration_throttle):
        self.logger = logger
        self.config = config
        self.data_manager = data_manager
        self.background_tasks = background_tasks
        self.user_manager = user_manager
        self.registrations = registrations
        self.login_throttle = login_throttle
        self.registration_throttle = registration_throttle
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

    def render_admin(self, approved=None):
        """The administration page; 'approved' is the account just created for a registration request."""
        cfg = self.cfg
        return render_template('admin.html',
                               users=self.user_manager.get_all_users(),
                               add_user_form=UserForm(),
                               registrations=self.registrations.pending(),
                               approved=approved,
                               menu_list=cfg["menu"]["menu_list"] if cfg else [],
                               cfg=json.dumps(mask_secrets(cfg) if cfg else cfg, indent=2),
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
