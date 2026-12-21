"""Tests of the routes with Flask's test client; database and network are replaced by stubs."""
import json
import logging
import re
from urllib.parse import urlparse

import pytest

from lib import user_manager as user_manager_module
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

    reloading = False
    reload_error = None

    def database_connected(self):
        return True

    def reload_in_background(self):
        self.reinitialised = True


class FakePrefixes:
    def find(self, callsign):
        return {"country": "Italy", "iso": "it", "match": callsign[:3]}


class FakeBackground:
    whoj = {}


class FakeSection:
    def get_data(self, *args):
        if args and args[0] != "EU":
            return None
        return {}


@pytest.fixture
def services(tmp_path, monkeypatch):
    monkeypatch.setattr(user_manager_module, "USER_DB_FILE", str(tmp_path / "users.db"))
    data = FakeData()
    data.heatmap_cbp = data.bar_graph_spm = data.line_graph_st = data.bubble_graph_hb = data.geo_graph_wdsl = FakeSection()
    data.pfxt = FakePrefixes()
    return {"config": FakeConfig(), "data_manager": data, "background_tasks": FakeBackground(),
            "user_manager": UserManager()}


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


def login_as(client, name, password):
    return client.post("/login", data={"username": name, "password": password})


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


def test_the_login_page_is_never_kept_in_a_cache(client):
    assert client.get("/login").headers["Cache-Control"] == "no-store"
    assert "no-store" not in client.get("/").headers["Cache-Control"]


def test_the_footer_shows_the_version_of_the_version_file(client):
    version = open("static/version.txt").read().strip()
    assert f'<span id="version">{version}</span>' in client.get("/").get_data(as_text=True)


def test_a_page_without_nonce_has_no_empty_nonce_in_the_policy():
    from lib.web.security import content_security_policy
    assert "nonce-" not in content_security_policy("")
    assert "'nonce-abc'" in content_security_policy("abc")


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
               ("/admin/registrations/abc/approve", {}), ("/admin/registrations/abc/reject", {}),
               ("/admin/user_mfa_off/iu1bow", {})]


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


REGISTRATION = {"callsign": "iu1new", "password": GOOD_PASSWORD, "confirm_password": GOOD_PASSWORD}


def registered(services):
    """The usernames in the database, without the default administrator that the application creates."""
    return [u.username for u in services["user_manager"].get_all_users(None) if u.username != "admin"]


def register(client, **changes):
    return client.post("/register", data={**REGISTRATION, **changes})


def test_registration_with_approval(client, services):
    services["config"].cfg["registration_mode"] = "approval"
    make_user(services, "iu1adm", "admin")
    response = register(client, email="new@example.org")
    assert response.status_code == 302 and response.headers["Location"].endswith("/login")
    new = services["user_manager"].get_user_by_username("IU1NEW")
    assert new.status == "pending" and new.email == "new@example.org" and new.callsign == "IU1NEW"
    assert not new.must_change_password     # the password is the one the user chose
    # it cannot log in until it is approved, and it is told why
    waiting = login_as(client, "IU1NEW", GOOD_PASSWORD)
    assert waiting.status_code == 200 and "waiting for the approval" in waiting.get_data(as_text=True)
    assert client.get("/change_password").status_code == 302
    login(client, "iu1adm")
    page = client.get("/admin").get_data(as_text=True)
    assert "IU1NEW" in page and "new@example.org" in page
    assert client.post("/admin/registrations/IU1NEW/approve").status_code == 302
    approved = services["user_manager"].get_user_by_username("IU1NEW")
    assert approved.status == "active" and approved.email is None     # the email is not kept
    client.get("/logout")
    assert login_as(client, "IU1NEW", GOOD_PASSWORD).status_code == 302


def test_a_rejected_registration_is_deleted_and_the_callsign_is_free_again(client, services):
    services["config"].cfg["registration_mode"] = "approval"
    make_user(services, "iu1adm", "admin")
    register(client)
    login(client, "iu1adm")
    assert client.post("/admin/registrations/IU1NEW/reject").status_code == 302
    assert services["user_manager"].get_user_by_username("IU1NEW") is None
    assert register(client).status_code == 302


def test_open_registration_is_active_at_once(client, services):
    services["config"].cfg["registration_mode"] = "open"
    register(client)
    assert services["user_manager"].get_user_by_username("IU1NEW").status == "active"
    assert login_as(client, "iu1new", GOOD_PASSWORD).status_code == 302   # the callsign is case insensitive


def test_the_old_setting_registration_enabled_means_approval(client, services):
    services["config"].cfg["registration_enabled"] = True
    services["config"].cfg.pop("registration_mode", None)
    register(client)
    assert services["user_manager"].get_user_by_username("IU1NEW").status == "pending"


@pytest.mark.parametrize("changes,message", [
    ({"callsign": "IU1BOW/P"}, "valid callsign"),
    ({"callsign": "hello"}, "valid callsign"),
    ({"password": "short", "confirm_password": "short"}, "at least 15 characters"),
    ({"password": "passwordpassword", "confirm_password": "passwordpassword"}, "too common"),
    ({"confirm_password": "another long passphrase 77"}, "must match"),
    ({"password": "iu1new is my callsign ok", "confirm_password": "iu1new is my callsign ok"}, "username"),
    ({"email": "not an email"}, "valid email"),
])
def test_invalid_registrations_are_refused(client, services, changes, message):
    services["config"].cfg["registration_mode"] = "open"
    response = register(client, **changes)
    assert response.status_code == 200 and message in response.get_data(as_text=True)
    assert registered(services) == []


def test_unknown_prefix_is_refused(client, services):
    services["config"].cfg["registration_mode"] = "open"
    services["data_manager"].pfxt = type("NoPrefixes", (), {"find": lambda self, c: {"country": "unknown country"}})()
    assert "prefix" in register(client).get_data(as_text=True)


def test_registered_callsign_cannot_be_registered_again(client, services):
    services["config"].cfg["registration_mode"] = "open"
    register(client)
    other = client.__class__(client.application, client.application.response_class)   # another visitor
    assert "already registered" in register(other).get_data(as_text=True)


def test_registration_requests_are_limited_for_each_address_and_in_total(client, services, monkeypatch):
    services["config"].cfg["registration_mode"] = "approval"
    for n in range(3):
        assert register(client, callsign=f"IU1AB{chr(65 + n)}").status_code == 302
    assert "Too many requests" in register(client, callsign="IU1ABD").get_data(as_text=True)
    monkeypatch.setattr("lib.web.auth_routes.MAX_PENDING", 3)
    other = client.application.test_client()
    other.environ_base["REMOTE_ADDR"] = "10.9.9.9"
    assert "waiting" in register(other, callsign="IU1ABE").get_data(as_text=True)


def test_robots_that_fill_the_trap_field_store_nothing(client, services):
    services["config"].cfg["registration_mode"] = "open"
    assert register(client, website="http://spam.example").status_code == 302
    assert registered(services) == []


def test_old_pending_registrations_expire(services):
    users = services["user_manager"]
    users.add_user("IU1OLD", GOOD_PASSWORD, status="pending")
    users.add_user("IU1NEW", GOOD_PASSWORD, status="pending")
    with users._db() as db:
        db.execute("UPDATE users SET created_at = created_at - ? WHERE username = 'IU1OLD'", (8 * 86400,))
    assert users.purge_pending(7 * 86400) == 1
    assert [u.username for u in users.pending_users()] == ["IU1NEW"]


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


# --- OpenAPI ---

def test_openapi_document_and_page(client):
    spec = client.get("/openapi.json")
    assert spec.status_code == 200 and spec.mimetype == "application/json"
    document = spec.get_json()
    assert document["openapi"].startswith("3.") and document["info"]["version"]
    page = client.get("/api.html")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert "/spotlist" in body and "/openapi.json" in body and "curl -X POST" in body


def test_every_documented_route_exists_and_no_json_route_is_missing(app, client):
    document = client.get("/openapi.json").get_json()
    documented = {(path, method.upper()) for path, item in document["paths"].items() for method in item}
    real = {(rule.rule, method) for rule in app.url_map.iter_rules() for method in rule.methods - {"HEAD", "OPTIONS"}}
    assert documented <= real
    # the JSON routes of the site: the pages and the administration are not part of the API
    api_endpoints = {"spotlist", "find_callsign_api", "get_heatmap_data", "get_dx_spots_per_month", "get_dx_spots_trend",
                     "get_dx_hour_band", "get_world_dx_spots_live", "ping", "status"}
    api_routes = {(rule.rule, method) for rule in app.url_map.iter_rules() if rule.endpoint in api_endpoints
                  for method in rule.methods - {"HEAD", "OPTIONS"}}
    assert api_routes == documented


def test_the_examples_of_the_document_are_accepted_by_the_site(client):
    document = client.get("/openapi.json").get_json()
    for path, item in document["paths"].items():
        for method, op in item.items():
            body = (op.get("requestBody") or {}).get("content", {}).get("application/json", {})
            examples = [e["value"] for e in (body.get("examples") or {}).values()] or ([body["example"]] if "example" in body else [])
            for example in examples or [None]:
                if method == "get":
                    response = client.get(path, query_string={"c": "IU1BOW"})
                else:
                    response = client.post(path, json=example if example is not None else {})
                assert response.status_code in (200, 204), (path, example, response.status_code)


def test_the_enumerations_follow_the_configuration(client):
    schemas = client.get("/openapi.json").get_json()["components"]["schemas"]
    assert schemas["SpotFilter"]["properties"]["dx_re"]["items"]["enum"] == ["EU"]


def test_code_spans_are_shown_as_code_and_the_rest_is_escaped():
    from lib.web import code_spans
    assert str(code_spans("use `a<b` or <script>")) == "use <code>a&lt;b</code> or &lt;script&gt;"


# --- the rules of the password are shown where a password is set ---

def test_change_password_page_shows_the_rules_and_the_check(client, services):
    make_user(services, "iu1bow")
    login(client, "iu1bow")
    html = client.get("/change_password").get_data(as_text=True)
    assert "at least 15 characters" in html and "up to 128" in html
    assert 'id="password-policy"' in html and "password_check.min.js" in html
    assert 'data-password-check' in html and 'data-username="iu1bow"' in html
    assert 'data-password-confirm="#new_password"' in html


def test_admin_page_shows_the_rules_and_the_check(client, services):
    make_user(services, "iu1adm", "admin")
    make_user(services, "iu1bow")
    login(client, "iu1adm")
    html = client.get("/admin").get_data(as_text=True)
    assert "at least 15 characters" in html and 'id="password-policy"' in html
    assert 'data-username-input="#username"' in html          # new user: the name typed in the form
    assert 'data-password-check="compact"' in html and 'data-username="iu1bow"' in html  # one line for each user


# --- spots sent to the cluster ---

def spot_setup(services, client, enabled=True, reply=(True, "")):
    services["config"].cfg["spot_send_enabled"] = enabled
    services["config"].cfg["telnet"] = {"telnet_host": "h", "telnet_port": "7300", "telnet_user": "N0CALL", "telnet_password": ""}
    services["data_manager"].band_frequencies = {"bands": [{"id": "20", "min": 14000.0, "max": 14350.0}]}
    sent = []
    ctx = client.application.extensions["spiderweb"]
    ctx.send_spot = lambda telnet, command, login=None: (
        sent.append((login[0] if login else telnet["telnet_user"], command) + ((login[1],) if login else ())), reply)[1]
    return sent


SPOT = {"dx_call": "iu1bow", "frequency": "14074", "comment": "FT8 -12 dB"}


def test_sending_spots_is_off_unless_the_sysop_turns_it_on(client, services):
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    assert client.get("/spot").status_code == 404
    assert "Send spot" not in client.get("/index.html").get_data(as_text=True)
    spot_setup(services, client)
    assert client.get("/spot").status_code == 200
    assert "Send spot" in client.get("/index.html").get_data(as_text=True)


def test_spots_need_a_logged_in_user(client, services):
    sent = spot_setup(services, client)
    assert client.get("/spot").status_code == 302
    assert client.post("/spot", data=SPOT).status_code == 302 and sent == []


def test_a_spot_is_sent_with_the_login_of_the_node_and_the_comment_as_typed(client, services):
    sent = spot_setup(services, client)
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    response = client.post("/spot", data=SPOT)
    assert response.status_code == 302
    assert sent == [("N0CALL", "dx 14074.0 IU1BOW FT8 -12 dB")]
    assert "Spot sent" in client.get("/spot").get_data(as_text=True)


def test_a_spot_is_refused_without_a_callsign_or_with_wrong_values(client, services):
    sent = spot_setup(services, client)
    make_user(services, "mario")      # the username is not a callsign
    login(client, "mario")
    assert "must be your callsign" in client.post("/spot", data=SPOT).get_data(as_text=True)
    make_user(services, "iu1abc")
    client.get("/logout")
    login(client, "iu1abc")
    for change in ({"frequency": "9999"}, {"dx_call": "no"}, {"comment": "x" * 31}):
        assert client.post("/spot", data={**SPOT, **change}).status_code == 200
    assert sent == []


def test_the_cluster_that_refuses_or_is_not_reachable_is_told_to_the_user(client, services):
    sent = spot_setup(services, client, reply=(False, "Sorry, you are not allowed"))
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    assert "did not accept" in client.post("/spot", data=SPOT, follow_redirects=True).get_data(as_text=True)
    def unreachable(telnet, command):
        raise ConnectionError("down")
    client.application.extensions["spiderweb"].send_spot = unreachable
    assert "not reachable" in client.post("/spot", data={**SPOT, "dx_call": "iu1xyz"}).get_data(as_text=True)


def test_spots_are_limited_and_the_same_spot_is_not_repeated(client, services):
    sent = spot_setup(services, client)
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    client.post("/spot", data=SPOT)
    assert "few minutes" in client.post("/spot", data=SPOT).get_data(as_text=True)
    for n in range(9):
        client.post("/spot", data={**SPOT, "dx_call": f"iu1x{chr(97 + n)}"})
    assert "too many spots" in client.post("/spot", data={**SPOT, "dx_call": "iu1zzz"}).get_data(as_text=True)
    assert len(sent) == 10


def test_a_spot_without_the_csrf_token_is_refused(app, services):
    sent = spot_setup(services, app.test_client())
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()
    make_user(services, "iu1abc")
    app.config["WTF_CSRF_ENABLED"] = False
    login(client, "iu1abc")
    app.config["WTF_CSRF_ENABLED"] = True
    assert client.post("/spot", data=SPOT).status_code == 400 and sent == []


def test_the_menu_shows_the_profile_icon(client, services):
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    page = client.get("/index.html").get_data(as_text=True)
    assert "bi-person-circle" in page and "Profile" in page and ">Account<" not in page


@pytest.mark.parametrize("path", ["/account", "/login", "/register", "/spot"])
def test_every_page_keeps_the_menu_and_the_footer(client, services, path):
    """Pages that render their template directly (profile, login, ...) must still show the menu of the site."""
    services["config"].cfg["registration_mode"] = "approval"
    services["config"].cfg["spot_send_enabled"] = True
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    page = client.get(path, follow_redirects=True).get_data(as_text=True)
    assert "Charts &amp; stats" in page or "Charts & stats" in page
    assert "Website unique visits" in page


def test_the_spot_form_marks_every_wrong_field(client, services):
    services["config"].cfg["spot_send_enabled"] = True
    services["data_manager"].band_frequencies = {"bands": [{"id": "20", "min": 14000.0, "max": 14350.0}]}
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    page = client.post("/spot", data={"dx_call": "HELLO", "frequency": "100", "comment": "x" * 31}).get_data(as_text=True)
    assert page.count("is-invalid") >= 3 and page.count('aria-invalid="true"') == 3
    assert "Enter the callsign of the station you heard" in page and "not in an amateur band" in page
    assert "at most 30 characters" in page
    page = client.post("/spot", data={"dx_call": "HELLO", "frequency": "14074", "comment": "ok"}).get_data(as_text=True)
    assert page.count('aria-invalid="true"') == 1       # only the callsign is wrong
    assert 'aria-invalid="None"' not in page            # WTForms writes None as text: it is not a valid value
    page = client.get("/spot").get_data(as_text=True)
    assert "aria-invalid" not in page                   # a field that is not wrong has no attribute at all


def test_send_spot_is_in_the_menu_after_the_other_items(client, services):
    services["config"].cfg["spot_send_enabled"] = True
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    page = client.get("/index.html").get_data(as_text=True)
    left = page.split('<ul class="navbar-nav me-auto')[1].split("</ul>")[0]
    right = page.split('<ul class="navbar-nav">')[1].split("</ul>")[0]
    assert "Send spot" in left and left.index("Privacy") < left.index("Send spot")
    assert "Send spot" not in right and "Profile" in right


@pytest.mark.parametrize("path", ["/login", "/account", "/account/mfa/setup", "/admin"])
def test_the_scripts_of_every_page_have_an_absolute_address(client, services, path):
    """A page in a folder (/account/mfa/setup) would look for 'static/...' in that folder and not find it."""
    make_user(services, "iu1adm", "admin")
    login(client, "iu1adm")
    page = client.get(path, follow_redirects=True).get_data(as_text=True)
    assert 'src="/static/' in page and 'src="static/' not in page and "href=\"static/" not in page


def test_the_menu_collapses_before_its_items_are_split_on_two_lines(client):
    page = client.get("/index.html").get_data(as_text=True)
    assert "navbar-expand-xl" in page and "navbar-expand-lg" not in page
    css = open("static/css/dev/style.css").read()
    assert ".navbar .nav-link" in css and "white-space: nowrap" in css
    assert ".navbar .nav-link" in open("static/css/rel/style.min.css").read()


def navbar_right(page):
    return page.split('<ul class="navbar-nav">')[1].split("</ul>")[0]


def test_the_menu_shows_who_is_logged_in_with_the_icon_and_the_name(client, services):
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    right = navbar_right(client.get("/index.html").get_data(as_text=True))
    assert 'bi-person-circle' in right and '<span class="nav-username">iu1abc</span>' in right
    assert "bi-gear" not in right and "Administration" not in right      # only for the administrators
    assert "Profile of iu1abc" in right and ">Profile<" not in right


def test_the_administrator_has_a_gear_without_words_and_the_name(client, services):
    make_user(services, "admin2", "admin")
    login(client, "admin2")
    right = navbar_right(client.get("/admin", follow_redirects=True).get_data(as_text=True))
    assert 'href="/admin"' in right and "bi-gear" in right and 'aria-label="Administration"' in right
    assert ">Admin<" not in right and ">Administration<" not in right             # no word, only the icon
    assert '<span class="nav-username">admin2</span>' in right
    assert right.index("bi-gear") < right.index("bi-person-circle") < right.index("Logout")


def test_the_login_message_says_the_user(client, services):
    make_user(services, "iu1abc")
    client.post("/login", data={"username": "iu1abc", "password": GOOD_PASSWORD})
    assert "Logged in as iu1abc." in client.get("/account").get_data(as_text=True)    # a page that shows the messages


@pytest.mark.parametrize("path", ["/index.html", "/plots.html", "/login", "/cookies.html", "/account"])
def test_the_sound_button_is_in_the_menu_bar_of_every_page(client, services, path):
    """The button was only in the spot list, so the menu bar changed when the user went to another page."""
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    page = client.get(path, follow_redirects=True).get_data(as_text=True)
    assert 'id="btn-sound"' in page and page.count('id="btn-sound"') == 1


def test_the_sound_code_is_loaded_with_every_page_not_only_with_the_spot_list():
    common, table = open("static/js/dev/common.js").read(), open("static/js/dev/table.js").read()
    assert "function toggle_sound" in common and "function play_beep" in common
    assert "function toggle_sound" not in table and "play_beep()" in table
    assert "function toggle_sound" in open("static/js/rel/common.min.js").read() or "toggle_sound" in open("static/js/rel/common.min.js").read()


@pytest.mark.parametrize("path", ["/index.html", "/plots.html", "/login", "/cookies.html", "/privacy.html", "/api.html", "/account"])
def test_every_page_has_one_main_landmark_with_the_content(client, services, path):
    """Accessibility (Lighthouse): the screen readers jump to the <main> element."""
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    page = client.get(path, follow_redirects=True).get_data(as_text=True)
    assert page.count("<main ") == 1 and page.count("</main>") == 1
    assert page.index("<main ") < page.index('class="ipcs') < page.index("</main>") < page.index("<footer")


def test_the_selects_have_a_name_for_the_screen_readers(client, services):
    make_user(services, "iu1adm", "admin")
    make_user(services, "iu1abc")
    login(client, "iu1adm")
    page = client.get("/admin").get_data(as_text=True)
    assert 'aria-label="Profile of iu1abc"' in page and 'aria-label="Profile of iu1adm"' in page
    assert '<select id="dxcalls" aria-label="DX call"' in client.get("/index.html").get_data(as_text=True)


def test_the_script_of_the_password_rules_makes_only_lists():
    """A <li> outside a list is not valid HTML (Lighthouse): the box of the rules is always a <ul>."""
    for path in ("static/js/dev/password_check.js", "static/js/rel/password_check.min.js"):
        source = open(path).read()
        assert "createElement(compact" not in source and 'createElement("div")' not in source
        assert source.count("createElement('ul')") + source.count('createElement("ul")') >= 2


def test_the_colors_with_little_contrast_are_replaced_in_the_style_and_in_its_minified_copy():
    """Lighthouse: at least 4.5:1 on the light backgrounds. Bootstrap is loaded later, so the selectors are more specific."""
    for path in ("static/css/dev/style.css", "static/css/rel/style.min.css"):
        css = open(path).read().replace(" ", "").replace("\n", "").replace("\t", "")
        for piece in ("html:root{", "--bs-link-color:#0a58ca", "htmlcode{color:#a8296a", ".btn.btn-outline-primary{",
                      ".badge.bg-secondary{--bs-secondary-rgb:86,94,100", ".password-rule-wait{color:#565e64"):
            assert piece in css, (path, piece)


def spot_as_user(services, client):
    sent = spot_setup(services, client)
    services["config"].cfg["spot_send_as_user"] = True
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    return sent


def test_a_spot_can_be_sent_with_the_callsign_of_the_user(client, services):
    sent = spot_as_user(services, client)
    assert client.post("/spot", data=SPOT).status_code == 302
    assert sent == [("IU1ABC", "dx 14074.0 IU1BOW FT8 -12 dB", None)]
    page = client.get("/spot").get_data(as_text=True)
    assert "in your name" in page and "(optional)" in page and "set/password" in page


def test_the_password_of_the_cluster_is_optional_but_checked_if_typed(client, services):
    sent = spot_as_user(services, client)
    assert "dx_password" in client.get("/spot").get_data(as_text=True)
    assert client.post("/spot", data=SPOT).status_code == 302            # no password: the cluster may not ask it
    assert sent == [("IU1ABC", "dx 14074.0 IU1BOW FT8 -12 dB", None)]
    sent.clear()
    for bad in ("two words", "a\nb"):
        page = client.post("/spot", data={**SPOT, "dx_password": bad}).get_data(as_text=True)
        assert "without spaces" in page and sent == []
    response = client.post("/spot", data={**SPOT, "dx_call": "iu1xyz", "dx_password": "s3cret"})
    assert response.status_code == 302
    assert sent == [("IU1ABC", "dx 14074.0 IU1XYZ FT8 -12 dB", "s3cret")]


def test_the_password_of_the_cluster_is_not_shown_again_nor_written_in_the_log(client, services, caplog):
    spot_as_user(services, client)
    with caplog.at_level("DEBUG"):
        page = client.post("/spot", data={**SPOT, "dx_password": "s3cret", "frequency": "100"}).get_data(as_text=True)
    assert "s3cret" not in page and "s3cret" not in caplog.text


def test_the_password_is_ignored_if_the_spots_are_not_sent_with_the_callsign_of_the_user(client, services):
    sent = spot_setup(services, client)
    make_user(services, "iu1abc")
    login(client, "iu1abc")
    assert "dx_password" not in client.get("/spot").get_data(as_text=True)
    client.post("/spot", data={**SPOT, "dx_password": "s3cret"})
    assert sent == [("N0CALL", "dx 14074.0 IU1BOW FT8 -12 dB")]


def test_the_password_is_saved_after_the_first_accepted_spot_and_used_for_the_next_ones(client, services):
    sent = spot_as_user(services, client)
    users = services["user_manager"]
    client.post("/spot", data={**SPOT, "dx_password": "s3cret"})
    assert users.cluster_password("iu1abc") == "s3cret"
    page = client.get("/spot").get_data(as_text=True)
    assert "is saved" in page and "s3cret" not in page
    client.post("/spot", data={**SPOT, "dx_call": "iu1xyz"})                  # no password typed
    assert sent[-1] == ("IU1ABC", "dx 14074.0 IU1XYZ FT8 -12 dB", "s3cret")
    client.post("/spot", data={**SPOT, "dx_call": "iu1xyz", "frequency": "14075", "dx_password": "other"})
    assert users.cluster_password("iu1abc") == "other"                        # a typed one replaces it


def test_the_saved_password_is_encrypted_in_the_database(client, services):
    import sqlite3
    spot_as_user(services, client)
    users = services["user_manager"]
    users.set_cluster_password("iu1abc", "s3cret")
    raw = sqlite3.connect(users.path).execute("SELECT cluster_password FROM users WHERE username = 'iu1abc'").fetchone()[0]
    assert raw and "s3cret" not in raw and users.cluster_password("iu1abc") == "s3cret"
    assert users.forget_cluster_password("iu1abc") and users.cluster_password("iu1abc") is None


def test_a_password_that_the_cluster_refuses_is_not_kept(client, services):
    from lib.dxtelnet import PASSWORD_REFUSED
    sent = spot_as_user(services, client)
    services["user_manager"].set_cluster_password("iu1abc", "old")
    ctx = client.application.extensions["spiderweb"]
    ctx.send_spot = lambda telnet, command, login=None: (False, PASSWORD_REFUSED)
    page = client.post("/spot", data=SPOT, follow_redirects=True).get_data(as_text=True)
    assert "did not accept the password" in page and services["user_manager"].cluster_password("iu1abc") is None


def test_the_user_can_forget_the_saved_password(client, services):
    spot_as_user(services, client)
    services["user_manager"].set_cluster_password("iu1abc", "s3cret")
    page = client.post("/spot", data={**SPOT, "dx_forget": "y"}).get_data(as_text=True)
    assert services["user_manager"].cluster_password("iu1abc") is None
    assert "is saved" not in page


def test_ping_says_that_the_site_is_alive_without_login_and_without_caching(client, services):
    response = client.get("/ping")
    assert response.status_code == 200 and response.get_json() == {"status": "ok"}
    assert response.headers["Cache-Control"] == "no-store" and response.mimetype == "application/json"
    assert "Set-Cookie" not in response.headers
    assert client.head("/ping").status_code == 200
    assert "/ping" not in client.get("/sitemap.xml").get_data(as_text=True)
    assert "/ping" in client.get("/openapi.json").get_json()["paths"]


def test_the_web_cannot_change_the_admin_password_when_the_environment_sets_it(client, services, monkeypatch):
    services["user_manager"].update_user_password("admin", GOOD_PASSWORD)    # the default administrator exists already
    make_user(services, "iu1adm", "admin")
    monkeypatch.setenv("SPIDERWEB_ADMINPASSWORD", "a-long-and-unusual-passphrase-42")
    login(client, "admin")
    response = client.get("/change_password")
    assert response.status_code == 302 and "change_password" not in response.headers["Location"]
    page = client.get("/admin").get_data(as_text=True)
    assert "set by an environment variable" in page.lower()
    # the same refusal for the route of the administration page
    client.post("/admin/update_user_password/admin", data={"new_password_for_admin": "another-long-passphrase-77"})
    assert services["user_manager"].verify_user("admin", GOOD_PASSWORD)
    # the other administrators are not affected
    client.post("/admin/update_user_password/iu1adm", data={"new_password_for_iu1adm": "another-long-passphrase-77"})
    assert services["user_manager"].verify_user("iu1adm", "another-long-passphrase-77")


def test_status_says_if_the_database_answers_without_login(client, services):
    services["data_manager"].database_connected = lambda: True
    response = client.get("/status")
    assert response.status_code == 200 and response.get_json() == {"database": "connected"}
    assert response.headers["Cache-Control"] == "no-store" and "Set-Cookie" not in response.headers
    services["data_manager"].database_connected = lambda: False
    assert client.get("/status").get_json() == {"database": "disconnected"}
    assert "/status" not in client.get("/sitemap.xml").get_data(as_text=True)
    assert "/status" in client.get("/openapi.json").get_json()["paths"]


def test_the_menu_bar_has_the_connection_indicator(client):
    page = client.get("/").get_data(as_text=True)
    assert 'id="db-status"' in page


def test_the_json_editor_says_what_the_environment_did_not_let_change(client, services, monkeypatch):
    make_user(services, "iu1adm", "admin")
    login(client, "iu1adm")
    monkeypatch.setenv("SPIDERWEB_DB_HOSTNAME", "cluster-db")
    edited = json.loads(json.dumps(services["config"].cfg))
    edited["mysql"]["host"] = "other"
    response = client.post("/admin/update_config", data={"configurations_data": json.dumps(edited)}, follow_redirects=True)
    assert "set by environment variables: mysql.host" in response.get_data(as_text=True)
