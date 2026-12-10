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

    def _init_data_objects(self):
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
                     "get_dx_hour_band", "get_world_dx_spots_live"}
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
