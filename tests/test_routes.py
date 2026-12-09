"""Tests of the routes with Flask's test client; database and network are replaced by stubs."""
import json
import logging
import re
from urllib.parse import urlparse

import pytest

from lib import registrations as registrations_module
from lib import user_manager as user_manager_module
from lib.registrations import RegistrationManager
from lib.user_manager import UserManager
from lib.web import create_app

GOOD_PASSWORD = "correct horse battery staple"

with open("cfg/config.json.template") as f:
    CONFIG = json.load(f)


class FakeConfig:
    def __init__(self):
        self.cfg = json.loads(json.dumps(CONFIG))
        self.saved = None

    def save_config(self, new_cfg):
        self.saved = new_cfg
        self.cfg = new_cfg
        return True


class FakeData:
    visits = {}
    adxo_events = []
    continents_cq = {"continents": [{"id": "EU"}]}
    band_frequencies = {"bands": []}
    modes_frequencies = {"modes": []}
    spotted = None

    def __init__(self):
        self.reinitialised = False

    def increment_visitor_count(self, environ, remote_addr):
        pass

    def get_dx_calls(self):
        return []

    def spotquery(self, parameters):
        FakeData.spotted = parameters
        return [{"dx": "IU1BOW"}]

    def _init_data_objects(self):
        self.reinitialised = True


class FakeBackground:
    whoj = {}


class FakeSection:
    def get_data(self, *args):
        if args and args[0] != "EU":
            return None
        return {}


@pytest.fixture
def services(tmp_path, monkeypatch):
    monkeypatch.setattr(user_manager_module, "USER_DB_FILE", str(tmp_path / "users.txt"))
    monkeypatch.setattr(registrations_module, "REGISTRATIONS_FILE", str(tmp_path / "registrations.json"))
    data = FakeData()
    data.heatmap_cbp = data.bar_graph_spm = FakeSection()
    return {"config": FakeConfig(), "data_manager": data, "background_tasks": FakeBackground(),
            "user_manager": UserManager(), "registrations": RegistrationManager()}


@pytest.fixture
def app(services):
    app = create_app(logging.getLogger("test"), secret_key="k" * 40, bandplan=False, **services)
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    return app


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(services, name, profile="user", must_change=False):
    services["user_manager"].add_user(name, GOOD_PASSWORD, profile, must_change_password=must_change)


def login(client, name):
    return client.post("/login", data={"username": name, "password": GOOD_PASSWORD})


# --- pages and security headers ---

@pytest.mark.parametrize("path", ["/", "/index.html", "/cookies.html", "/privacy.html", "/bandplan.html",
                                  "/plots.html", "/callsign.html?c=IU1BOW", "/login", "/sitemap.xml", "/offline.html"])
def test_public_pages_are_served(client, path):
    assert client.get(path).status_code == 200


def test_security_headers_and_a_nonce_that_matches_the_page(client):
    response = client.get("/")
    csp = response.headers["Content-Security-Policy"]
    nonce = re.search(r"'nonce-([0-9a-f]+)'", csp).group(1)
    assert f'nonce="{nonce}"' in response.get_data(as_text=True)
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert "Strict-Transport-Security" not in response.headers  # plain http
    assert "unsafe-inline" not in csp


def test_every_request_has_its_own_nonce(client):
    nonces = {re.search(r"'nonce-([0-9a-f]+)'", client.get("/").headers["Content-Security-Policy"]).group(1)
              for _ in range(3)}
    assert len(nonces) == 3


def test_hsts_only_over_https(client):
    assert "Strict-Transport-Security" in client.get("/", base_url="https://localhost").headers


def test_charts_page_may_use_inline_styles(client):
    assert "unsafe-inline" in client.get("/plots.html").headers["Content-Security-Policy"]


def test_sitemap_does_not_list_private_pages(client):
    body = client.get("/sitemap.xml").get_data(as_text=True)
    assert "/index.html" in body
    for hidden in ("/login", "/admin", "/register", "/logout"):
        assert hidden + "<" not in body


def test_pages_without_configuration_show_an_error(app, services):
    services["config"].cfg = None
    page = app.test_client().get("/privacy.html")
    assert page.status_code == 503 and "Configuration not loaded" in page.get_data(as_text=True)


# --- login and permissions ---

def test_login_logout_and_wrong_password(client, services):
    make_user(services, "iu1bow")
    assert client.post("/login", data={"username": "iu1bow", "password": "wrong password here"}).status_code == 200
    assert client.get("/admin").status_code == 302  # not logged in
    assert login(client, "iu1bow").status_code == 302
    assert client.get("/logout").status_code == 302
    assert client.get("/change_password").status_code == 302  # logged out again


def test_login_is_blocked_after_too_many_failures(client, services):
    make_user(services, "iu1bow")
    for _ in range(5):
        client.post("/login", data={"username": "iu1bow", "password": "wrong password here"})
    assert login(client, "iu1bow").status_code == 429


def test_a_post_without_csrf_token_is_refused(app, services):
    app.config["WTF_CSRF_ENABLED"] = True
    make_user(services, "iu1bow")
    assert app.test_client().post("/login", data={"username": "iu1bow", "password": GOOD_PASSWORD}).status_code == 400


ADMIN_POSTS = [("/admin/add_user", {}), ("/admin/delete_user/iu1bow", {}), ("/admin/update_config", {}),
               ("/admin/update_user_password/iu1bow", {}), ("/admin/update_user_profile/iu1bow", {}),
               ("/admin/registrations/abc/approve", {}), ("/admin/registrations/abc/reject", {})]


@pytest.mark.parametrize("path,data", ADMIN_POSTS)
def test_admin_actions_are_denied_to_normal_users(client, services, path, data):
    make_user(services, "iu1bow")
    make_user(services, "iu1adm", "admin")
    login(client, "iu1bow")
    response = client.post(path, data=data)
    assert response.status_code == 302 and urlparse(response.headers["Location"]).path in ("/", "/index.html")
    assert services["user_manager"].get_user_by_username("iu1bow") is not None
    assert services["user_manager"].get_user_by_username("iu1bow").profile == "user"


def test_admin_page_needs_an_administrator(client, services):
    make_user(services, "iu1bow")
    make_user(services, "iu1adm", "admin")
    assert client.get("/admin").status_code == 302
    login(client, "iu1bow")
    assert client.get("/admin").status_code == 302
    client.get("/logout")
    login(client, "iu1adm")
    assert client.get("/admin").status_code == 200


def test_the_initial_password_must_be_changed_before_using_the_administration(client, services):
    make_user(services, "iu1adm", "admin", must_change=True)
    login(client, "iu1adm")
    response = client.get("/admin")
    assert response.status_code == 302 and "change_password" in response.headers["Location"]


def test_admin_cannot_delete_or_demote_itself(client, services):
    make_user(services, "iu1adm", "admin")
    login(client, "iu1adm")
    client.post("/admin/delete_user/iu1adm")
    client.post("/admin/update_user_profile/iu1adm", data={"new_profile_for_iu1adm": "user"})
    user = services["user_manager"].get_user_by_username("iu1adm")
    assert user is not None and user.profile == "admin"


def test_config_is_validated_and_secrets_are_kept(client, services):
    make_user(services, "iu1adm", "admin")
    services["config"].cfg["mysql"]["passwd"] = "s3cret"
    login(client, "iu1adm")
    page = client.get("/admin").get_data(as_text=True)
    assert "s3cret" not in page and "********" in page

    bad = json.loads(json.dumps(services["config"].cfg))
    bad["timer"]["interval"] = 5
    client.post("/admin/update_config", data={"configurations_data": json.dumps(bad)})
    assert services["config"].saved is None

    good = json.loads(json.dumps(services["config"].cfg))
    good["mysql"]["passwd"] = "********"
    good["mycallsign"] = "IU1ZZZ"
    client.post("/admin/update_config", data={"configurations_data": json.dumps(good)})
    assert services["config"].saved["mycallsign"] == "IU1ZZZ"
    assert services["config"].saved["mysql"]["passwd"] == "s3cret"


# --- registration ---

def test_registration_is_off_by_default(client):
    assert client.get("/register").status_code == 404


def test_registration_request_and_approval(client, services):
    services["config"].cfg["registration_enabled"] = True
    make_user(services, "iu1adm", "admin")
    client.post("/register", data={"callsign": "iu1new", "email": "new@example.org"})
    pending = services["registrations"].pending()
    assert len(pending) == 1 and pending[0]["callsign"] == "IU1NEW"
    login(client, "iu1adm")
    page = client.post(f"/admin/registrations/{pending[0]['id']}/approve").get_data(as_text=True)
    assert "mailto:new%40example.org" in page
    new = services["user_manager"].get_user_by_username("IU1NEW") or services["user_manager"].get_user_by_username("iu1new")
    assert new is not None and new.must_change_password


# --- JSON api ---

def test_spotlist_validates_and_returns_json(client, services):
    assert client.post("/spotlist", json=[1]).status_code == 400
    assert client.post("/spotlist", data="x", content_type="application/json").status_code == 400
    response = client.post("/spotlist", json={"band": ["20"]})
    assert response.status_code == 200 and response.mimetype == "application/json"
    assert FakeData.spotted == {"band": ["20"]}
    assert response.get_json() == [{"dx": "IU1BOW"}]


def test_spotlist_without_configuration(app, services):
    services["config"].cfg = None
    assert app.test_client().post("/spotlist", json={}).status_code == 500


@pytest.mark.parametrize("body", [{}, {"continent": 5}, {"continent": ""}, {"continent": "X" * 20}, None])
def test_heatmap_refuses_a_wrong_continent(client, body):
    response = client.post("/plot_get_heatmap_data", json=body) if body is not None else \
        client.post("/plot_get_heatmap_data", data="x", content_type="application/json")
    assert response.status_code == 400


def test_heatmap_refuses_an_unknown_continent(client):
    assert client.post("/plot_get_heatmap_data", json={"continent": "XX"}).status_code == 400


def test_empty_chart_data_is_no_content(client):
    assert client.post("/plot_get_heatmap_data", json={"continent": "EU"}).status_code == 204
    assert client.post("/plot_get_dx_spots_per_month").status_code == 204


# --- behind a reverse proxy ---

def proxied_app(services, hops):
    services["config"].cfg["proxy_hops"] = hops
    app = create_app(logging.getLogger("test"), secret_key="k" * 40, bandplan=False, **services)
    app.config["WTF_CSRF_ENABLED"] = False
    return app


def test_without_declared_proxies_the_forwarded_headers_are_ignored(app, services):
    make_user(services, "iu1bow")
    client = app.test_client()
    for n in range(5):  # a forged header must not give a new address to the attacker
        client.post("/login", data={"username": "iu1bow", "password": "wrong password here"},
                    headers={"X-Forwarded-For": f"10.0.0.{n}"})
    assert login(client, "iu1bow").status_code == 429


def test_behind_a_proxy_each_visitor_has_its_own_login_limit(services):
    make_user(services, "iu1bow")
    client = proxied_app(services, 1).test_client()
    for _ in range(5):
        client.post("/login", data={"username": "iu1bow", "password": "wrong password here"},
                    headers={"X-Forwarded-For": "203.0.113.7"})
    blocked = client.post("/login", data={"username": "iu1bow", "password": GOOD_PASSWORD},
                          headers={"X-Forwarded-For": "203.0.113.7"})
    other = client.post("/login", data={"username": "iu1bow", "password": GOOD_PASSWORD},
                        headers={"X-Forwarded-For": "198.51.100.9"})
    assert blocked.status_code == 429 and other.status_code == 302


def test_behind_an_https_proxy_the_cookie_is_secure(services):
    make_user(services, "iu1bow")
    client = proxied_app(services, 1).test_client()
    response = client.post("/login", data={"username": "iu1bow", "password": GOOD_PASSWORD},
                           headers={"X-Forwarded-Proto": "https"})
    assert "Secure" in response.headers["Set-Cookie"]
    assert "Strict-Transport-Security" in response.headers
    plain = proxied_app(services, 1).test_client().post(
        "/login", data={"username": "iu1bow", "password": GOOD_PASSWORD})
    assert "Secure" not in plain.headers["Set-Cookie"]


@pytest.mark.parametrize("value", [-1, 6, "1", True, 1.5])
def test_proxy_hops_must_be_a_small_number(value):
    from lib.config_schema import validate_config
    cfg = json.loads(json.dumps(CONFIG))
    cfg["proxy_hops"] = value
    assert validate_config(cfg)


# --- sessions: lifetime, rotation of the keys, change of password ---

def test_a_session_ends_when_the_password_is_changed(app, services):
    make_user(services, "iu1bow")
    make_user(services, "iu1adm", "admin")
    user, admin = app.test_client(), app.test_client()
    login(user, "iu1bow")
    login(admin, "iu1adm")
    assert user.get("/change_password").status_code == 200
    admin.post("/admin/update_user_password/iu1bow", data={"new_password_for_iu1bow": "another long passphrase 77"})
    assert user.get("/change_password").status_code == 302  # the old session is not valid any more
    assert admin.get("/admin").status_code == 200  # the administrator is not affected


def test_a_cookie_with_the_old_format_is_not_accepted(app, services):
    make_user(services, "iu1bow")
    client = app.test_client()
    with client.session_transaction() as session:
        session["_user_id"] = "iu1bow"  # plain username, without the fingerprint of the password
        session["_fresh"] = True
    assert client.get("/change_password").status_code == 302


def test_a_session_expires_after_session_hours(app, services, monkeypatch):
    import time
    make_user(services, "iu1bow")
    services["config"].cfg["session_hours"] = 2
    client = app.test_client()
    login(client, "iu1bow")
    assert client.get("/change_password").status_code == 200
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 3 * 3600)
    assert client.get("/change_password").status_code == 302


def test_a_session_survives_the_rotation_of_the_keys(services, tmp_path, monkeypatch):
    import time
    from lib import constants
    monkeypatch.setattr(constants, "SECRET_KEY_FILE", str(tmp_path / "keys.json"))
    app = create_app(logging.getLogger("test"), bandplan=False, **services)  # real key ring
    app.config["WTF_CSRF_ENABLED"] = False
    make_user(services, "iu1bow")
    client = app.test_client()
    login(client, "iu1bow")
    first_key = app.config["SECRET_KEY"]

    ring = app.extensions["spiderweb_keyring"]
    real_clock, real_monotonic = ring.clock, time.monotonic
    ring.clock = lambda: real_clock() + 31 * 86400
    monkeypatch.setattr("lib.web.sessions.time.monotonic", lambda: real_monotonic() + 100000)
    assert client.get("/change_password").status_code == 200  # still logged in
    assert app.config["SECRET_KEY"] != first_key and app.config["SECRET_KEY_FALLBACKS"] == [first_key]


@pytest.mark.parametrize("value", [0, -1, 721, "12", True, 1.5])
def test_session_hours_must_be_a_reasonable_number(value):
    from lib.config_schema import validate_config
    cfg = json.loads(json.dumps(CONFIG))
    cfg["session_hours"] = value
    assert validate_config(cfg)
