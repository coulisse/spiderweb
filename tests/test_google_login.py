"""Login and registration with Google, with a fake provider (no network)."""
import pytest

from tests.test_routes import GOOD_PASSWORD, app, client, login_as, make_user, services, registered  # noqa: F401

GOOGLE = {"enabled": True, "client_id": "id.apps.googleusercontent.com", "client_secret": "secret"}


class FakeGoogle:
    """What Authlib gives: authorize_redirect and authorize_access_token."""
    def __init__(self, userinfo):
        self.userinfo = userinfo
        self.redirected_to = None
        self.fail = False

    def authorize_redirect(self, redirect_uri, **extra):
        from flask import redirect
        self.redirected_to = redirect_uri
        self.extra = extra
        return redirect("https://accounts.google.com/o/oauth2/v2/auth?fake=1")

    def authorize_access_token(self):
        if self.fail:
            raise ValueError("bad state")
        return {"userinfo": self.userinfo}


def info(sub="g-1", verified=True, email="mario@example.org"):
    return {"sub": sub, "email": email, "email_verified": verified, "name": "Mario"}


@pytest.fixture
def google(client, services):
    services["config"].cfg["google_login"] = dict(GOOGLE)
    services["config"].cfg["registration_mode"] = "approval"
    fake = FakeGoogle(info())
    client.application.extensions["spiderweb"].google_client_factory = lambda: fake
    return fake


def go(client):
    """Start the login and come back from Google."""
    client.get("/auth/google/login")
    return client.get("/auth/google/callback")


def test_without_the_configuration_google_does_not_exist(client, services):
    for url in ("/auth/google/login", "/auth/google/callback", "/auth/google/callsign"):
        assert client.get(url).status_code == 404
    assert "Continue with Google" not in client.get("/login", base_url="https://site.example").get_data(as_text=True)


def test_disabled_or_incomplete_is_like_absent(client, services):
    for section in ({"enabled": False, "client_id": "a", "client_secret": "b"}, {"enabled": True, "client_id": "a"}):
        services["config"].cfg["google_login"] = section
        assert client.get("/auth/google/login").status_code == 404


def test_the_button_needs_https_or_localhost(client, services, google):
    assert "Continue with Google" in client.get("/login", base_url="https://site.example").get_data(as_text=True)
    assert "Continue with Google" in client.get("/login", base_url="http://localhost:5000").get_data(as_text=True)
    assert "Continue with Google" not in client.get("/login", base_url="http://site.example").get_data(as_text=True)


def test_return_address_comes_from_the_address_of_the_visitor(client, services, google):
    client.get("/auth/google/login", base_url="https://www.example.org")
    assert google.redirected_to == "https://www.example.org/auth/google/callback"
    client.get("/auth/google/login", base_url="http://localhost:5000")
    assert google.redirected_to == "http://localhost:5000/auth/google/callback"
    services["config"].cfg["google_login"]["redirect_uri"] = "https://fixed.example/auth/google/callback"
    client.get("/auth/google/login")
    assert google.redirected_to == "https://fixed.example/auth/google/callback"


def test_session_cookie_is_lax_only_when_google_is_enabled(client, services):
    services["config"].cfg.pop("google_login", None)
    make_user(services, "iu1bow")
    assert "SameSite=Strict" in login_as(client, "iu1bow", GOOD_PASSWORD).headers["Set-Cookie"]
    client.get("/logout")
    services["config"].cfg["google_login"] = dict(GOOGLE)
    assert "SameSite=Lax" in login_as(client, "iu1bow", GOOD_PASSWORD).headers["Set-Cookie"]


def test_first_google_login_asks_the_callsign_and_waits_for_approval(client, services, google):
    assert go(client).headers["Location"].endswith("/auth/google/callsign")
    assert registered(services) == []     # nothing is created before the callsign
    page = client.post("/auth/google/callsign", data={"callsign": "iu1new"})
    assert page.status_code == 302 and page.headers["Location"].endswith("/login")
    user = services["user_manager"].get_user_by_username("IU1NEW")
    assert user.status == "pending" and user.source == "google" and not user.has_password
    assert user.email == "mario@example.org"
    assert services["user_manager"].get_user_by_identity("google", "g-1").username == "IU1NEW"
    # until the approval it cannot log in, neither with Google
    assert "waiting" in client.get(go(client).headers["Location"], follow_redirects=True).get_data(as_text=True)
    assert client.get("/account").status_code == 302


def test_after_the_approval_google_logs_in(client, services, google):
    go(client)
    client.post("/auth/google/callsign", data={"callsign": "IU1NEW"})
    services["user_manager"].approve_user("IU1NEW")
    response = go(client)
    assert response.status_code == 302 and response.headers["Location"].endswith("/index.html")
    assert "IU1NEW" in client.get("/account").get_data(as_text=True)


def test_open_registration_with_google_logs_in_at_once(client, services, google):
    services["config"].cfg["registration_mode"] = "open"
    go(client)
    assert client.post("/auth/google/callsign", data={"callsign": "IU1NEW"}).status_code == 302
    assert client.get("/account").status_code == 200
    assert services["user_manager"].get_user_by_username("IU1NEW").email is None   # no need to keep it


def test_registration_closed_does_not_create_accounts(client, services, google):
    services["config"].cfg["registration_mode"] = "off"
    assert go(client).headers["Location"].endswith("/login")
    assert registered(services) == []
    assert client.get("/auth/google/callsign").headers["Location"].endswith("/login")


def test_unverified_email_is_refused(client, services, google):
    google.userinfo = info(verified=False)
    assert go(client).headers["Location"].endswith("/login")
    assert client.get("/auth/google/callsign").headers["Location"].endswith("/login")
    google.userinfo = {"sub": "g-1", "email_verified": True}     # without email
    assert go(client).headers["Location"].endswith("/login")


def test_error_from_google_does_not_log_in(client, services, google):
    google.fail = True
    response = go(client)
    assert response.headers["Location"].endswith("/login") and registered(services) == []


def test_invalid_or_taken_callsign_is_refused_after_google(client, services, google):
    make_user(services, "IU1TKN")
    go(client)
    for callsign in ("IU1BOW/P", "hello", "iu1tkn"):
        assert client.post("/auth/google/callsign", data={"callsign": callsign}).status_code == 200
    assert registered(services) == ["IU1TKN"]


def test_the_email_is_never_used_to_find_an_account(client, services, google):
    make_user(services, "iu1mario")
    services["user_manager"].get_user_by_username("iu1mario").email = "mario@example.org"
    assert go(client).headers["Location"].endswith("/auth/google/callsign")   # a new account, not iu1mario


def test_link_and_unlink_from_the_account_page(client, services, google):
    make_user(services, "iu1bow")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    client.post("/auth/google/link")
    assert client.get("/auth/google/callback").headers["Location"].endswith("/account")
    assert services["user_manager"].has_identity("iu1bow", "google")
    client.get("/logout")
    assert go(client).status_code == 302
    assert "iu1bow" in client.get("/account").get_data(as_text=True).lower()
    assert client.post("/auth/google/unlink").status_code == 302
    assert not services["user_manager"].has_identity("iu1bow", "google")


def test_a_google_account_cannot_be_linked_to_two_users(client, services, google):
    make_user(services, "iu1one")
    make_user(services, "iu1two")
    services["user_manager"].link_identity("iu1one", "google", "g-1")
    login_as(client, "iu1two", GOOD_PASSWORD)
    client.post("/auth/google/link")
    client.get("/auth/google/callback")
    assert not services["user_manager"].has_identity("iu1two", "google")


def test_who_has_no_password_cannot_unlink_but_can_set_one(client, services, google):
    services["config"].cfg["registration_mode"] = "open"
    go(client)
    client.post("/auth/google/callsign", data={"callsign": "IU1NEW"})
    client.post("/auth/google/unlink")
    assert services["user_manager"].has_identity("IU1NEW", "google")        # still linked
    client.post("/account/password", data={"password": "short", "confirm_password": "short"})
    assert not services["user_manager"].get_user_by_username("IU1NEW").has_password
    client.post("/account/password", data={"password": GOOD_PASSWORD, "confirm_password": GOOD_PASSWORD})
    assert services["user_manager"].get_user_by_username("IU1NEW").has_password
    assert client.get("/account").status_code == 200     # the session is still valid
    client.post("/auth/google/unlink")
    assert not services["user_manager"].has_identity("IU1NEW", "google")
    client.get("/logout")
    assert login_as(client, "IU1NEW", GOOD_PASSWORD).status_code == 302


def test_a_password_cannot_be_replaced_with_the_set_password_form(client, services, google):
    make_user(services, "iu1bow")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    client.post("/account/password", data={"password": "another long passphrase 77", "confirm_password": "another long passphrase 77"})
    client.get("/logout")
    assert login_as(client, "iu1bow", GOOD_PASSWORD).status_code == 302


def test_google_not_reachable_is_told_to_the_user(client, services, google):
    def unreachable(redirect_uri):
        raise ConnectionError("no network")
    google.authorize_redirect = unreachable
    response = client.get("/auth/google/login")
    assert response.status_code == 302 and response.headers["Location"].endswith("/login")


# --- two-step verification with the linked Google account ---

def mfa_user(services, google, name="iu1bow", sub="g-1"):
    make_user(services, name)
    services["user_manager"].link_identity(name, "google", sub)
    return name


def turn_on(client, google, name="iu1bow"):
    login_as(client, name, GOOD_PASSWORD)
    response = client.post("/account/mfa/on")
    assert response.status_code == 302 and google.extra == {"prompt": "select_account"}
    assert client.get("/auth/google/callback").headers["Location"].endswith("/account")


def test_the_user_turns_on_and_off_the_two_step_verification(client, services, google):
    mfa_user(services, google)
    turn_on(client, google)
    assert services["user_manager"].get_user_by_username("iu1bow").mfa
    assert "Turn off" in client.get("/account").get_data(as_text=True)
    client.post("/account/mfa/off")
    assert client.get("/auth/google/callback").headers["Location"].endswith("/account")
    assert not services["user_manager"].get_user_by_username("iu1bow").mfa


def test_a_wrong_google_account_cannot_turn_it_on_or_off(client, services, google):
    mfa_user(services, google)
    login_as(client, "iu1bow", GOOD_PASSWORD)
    google.userinfo = info(sub="somebody-else")
    client.post("/account/mfa/on")
    client.get("/auth/google/callback")
    assert not services["user_manager"].get_user_by_username("iu1bow").mfa
    services["user_manager"].set_mfa("iu1bow", True)
    client.post("/account/mfa/off")
    client.get("/auth/google/callback")
    assert services["user_manager"].get_user_by_username("iu1bow").mfa


def test_it_needs_a_password_and_a_linked_google_account(client, services, google):
    make_user(services, "iu1bow")                                  # not linked
    login_as(client, "iu1bow", GOOD_PASSWORD)
    assert "Turn on" not in client.get("/account").get_data(as_text=True)
    client.post("/account/mfa/on")
    assert google.redirected_to is None and not services["user_manager"].get_user_by_username("iu1bow").mfa
    assert client.post("/account/mfa/unknown").status_code == 404


def test_with_the_verification_the_password_is_not_enough(client, services, google):
    mfa_user(services, google)
    services["user_manager"].set_mfa("iu1bow", True)
    response = login_as(client, "iu1bow", GOOD_PASSWORD)
    assert response.headers["Location"].endswith("/login/mfa")
    assert client.get("/account").status_code == 302                  # not logged in yet
    assert client.get("/login/mfa").status_code == 200
    assert client.post("/login/mfa/start").status_code == 302 and google.extra == {"prompt": "select_account"}
    assert client.get("/auth/google/callback").status_code == 302
    assert client.get("/account").status_code == 200                  # now it is


def test_the_wrong_google_account_does_not_complete_the_login(client, services, google):
    mfa_user(services, google)
    services["user_manager"].set_mfa("iu1bow", True)
    login_as(client, "iu1bow", GOOD_PASSWORD)
    client.post("/login/mfa/start")
    google.userinfo = info(sub="an-attacker")
    assert client.get("/auth/google/callback").headers["Location"].endswith("/login")
    assert client.get("/account").status_code == 302
    assert client.get("/login/mfa").headers["Location"].endswith("/login")   # one attempt for each password


def test_a_google_account_linked_to_another_user_does_not_help(client, services, google):
    mfa_user(services, google)
    services["user_manager"].set_mfa("iu1bow", True)
    make_user(services, "iu1two")
    services["user_manager"].link_identity("iu1two", "google", "g-2")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    client.post("/login/mfa/start")
    google.userinfo = info(sub="g-2")
    client.get("/auth/google/callback")
    assert client.get("/account").status_code == 302


def test_the_time_to_confirm_is_limited(client, services, google, monkeypatch):
    import time as real_time
    mfa_user(services, google)
    services["user_manager"].set_mfa("iu1bow", True)
    login_as(client, "iu1bow", GOOD_PASSWORD)
    later = real_time.time() + 600
    monkeypatch.setattr("lib.web.google_routes.time.time", lambda: later)
    assert client.get("/login/mfa").headers["Location"].endswith("/login")
    assert client.post("/login/mfa/start").headers["Location"].endswith("/login")
    assert google.redirected_to is None           # Google is not even contacted
    assert client.get("/account").status_code == 302


def test_the_mfa_page_needs_the_password_first(client, services, google):
    assert client.get("/login/mfa").headers["Location"].endswith("/login")
    assert client.post("/login/mfa/start").headers["Location"].endswith("/login")


def test_without_google_a_user_with_the_verification_cannot_log_in(client, services, google):
    mfa_user(services, google)
    services["user_manager"].set_mfa("iu1bow", True)
    services["config"].cfg["google_login"]["enabled"] = False
    response = login_as(client, "iu1bow", GOOD_PASSWORD)
    assert response.status_code == 200 and client.get("/account").status_code == 302


def test_the_google_account_cannot_be_unlinked_while_the_verification_is_on(client, services, google):
    mfa_user(services, google)
    services["user_manager"].set_mfa("iu1bow", True)
    services["user_manager"].set_mfa("iu1bow", False)
    client.get("/auth/google/login")
    client.get("/auth/google/callback")                               # login with Google
    services["user_manager"].set_mfa("iu1bow", True)
    client.post("/auth/google/unlink")
    assert services["user_manager"].has_identity("iu1bow", "google")


def test_the_administrator_can_turn_it_off_for_a_user(client, services, google):
    mfa_user(services, google)
    services["user_manager"].set_mfa("iu1bow", True)
    make_user(services, "iu1adm", "admin")
    login_as(client, "iu1adm", GOOD_PASSWORD)
    assert "Turn off" in client.get("/admin").get_data(as_text=True)
    assert client.post("/admin/user_mfa_off/iu1bow").status_code == 302
    assert not services["user_manager"].get_user_by_username("iu1bow").mfa


def test_a_normal_user_cannot_turn_it_off_for_others(client, services, google):
    mfa_user(services, google)
    services["user_manager"].set_mfa("iu1bow", True)
    make_user(services, "iu1two")
    login_as(client, "iu1two", GOOD_PASSWORD)
    client.post("/admin/user_mfa_off/iu1bow")
    assert services["user_manager"].get_user_by_username("iu1bow").mfa


# --- login with Google when the two-step verification is on: the password is the second step ---

def google_first(client, google, name="iu1bow"):
    mfa_user_services = client.application.extensions["spiderweb"].user_manager
    mfa_user_services.set_mfa(name, True)
    client.get("/auth/google/login")
    return client.get("/auth/google/callback")


def test_google_alone_is_not_enough_with_the_verification(client, services, google):
    mfa_user(services, google)
    response = google_first(client, google)
    assert response.headers["Location"].endswith("/login/password")
    assert client.get("/account").status_code == 302                   # not logged in yet
    assert client.get("/login/password").status_code == 200


def test_the_password_completes_the_login_with_google(client, services, google):
    mfa_user(services, google)
    google_first(client, google)
    response = client.post("/login/password", data={"password": GOOD_PASSWORD})
    assert response.status_code == 302 and response.headers["Location"].endswith("/index.html")
    assert client.get("/account").status_code == 200


def test_a_wrong_password_after_google_does_not_log_in(client, services, google):
    mfa_user(services, google)
    google_first(client, google)
    assert client.post("/login/password", data={"password": "wrong password here"}).status_code == 200
    assert client.get("/account").status_code == 302
    assert client.post("/login/password", data={"password": GOOD_PASSWORD}).status_code == 302   # it can try again
    assert client.get("/account").status_code == 200


def test_the_password_after_google_is_limited_like_the_login(client, services, google):
    mfa_user(services, google)
    google_first(client, google)
    for _ in range(10):
        client.post("/login/password", data={"password": "wrong password here"})
    assert client.post("/login/password", data={"password": GOOD_PASSWORD}).status_code == 429
    assert client.get("/account").status_code == 302


def test_the_password_page_needs_google_first(client, services, google):
    assert client.get("/login/password").headers["Location"].endswith("/login")
    assert client.post("/login/password", data={"password": GOOD_PASSWORD}).headers["Location"].endswith("/login")


def test_the_time_to_enter_the_password_is_limited(client, services, google, monkeypatch):
    import time as real_time
    mfa_user(services, google)
    google_first(client, google)
    later = real_time.time() + 600
    monkeypatch.setattr("lib.web.google_routes.time.time", lambda: later)
    assert client.post("/login/password", data={"password": GOOD_PASSWORD}).headers["Location"].endswith("/login")
    assert client.get("/account").status_code == 302


def test_without_the_verification_google_logs_in_at_once(client, services, google):
    mfa_user(services, google)
    client.get("/auth/google/login")
    assert client.get("/auth/google/callback").headers["Location"].endswith("/index.html")
