"""Two-step verification with an authenticator app (TOTP), with codes computed like the phone does."""
import re
import time

import pytest

from lib import totp
from tests.test_routes import GOOD_PASSWORD, app, client, login_as, make_user, services  # noqa: F401

RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"      # "12345678901234567890" of RFC 6238


def now_code(secret):
    return totp._code(secret, int(time.time() // totp.PERIOD))


def next_code(secret):
    return totp._code(secret, int(time.time() // totp.PERIOD) + 1)


def turn_on(client, services, name="iu1bow", password=GOOD_PASSWORD):
    """Do what the user does: open the page, read the secret, enter the code and the password."""
    page = client.get("/account/mfa/setup").get_data(as_text=True)
    secret = re.search(r"<code[^>]*>([A-Z2-7]+)</code>", page).group(1)
    response = client.post("/account/mfa/setup", data={"code": now_code(secret), "password": password})
    return secret, response


@pytest.fixture
def user(services, client):
    make_user(services, "iu1bow")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    return "iu1bow"


# --- the codes ---

def test_codes_follow_the_rfc_6238_vectors():
    assert totp._code(RFC_SECRET, 59 // 30) == "287082"
    assert totp._code(RFC_SECRET, 1111111109 // 30) == "081804"
    assert totp._code(RFC_SECRET, 2000000000 // 30) == "279037"


def test_a_code_is_valid_for_a_short_time_and_only_once():
    secret, now = totp.new_secret(), 1700000000
    code = totp._code(secret, now // 30)
    assert totp.verify(secret, code, now=now) == now // 30
    assert totp.verify(secret, code, now=now + 30) == now // 30        # the phone is a little late
    assert totp.verify(secret, code, now=now + 120) is None             # too old
    assert totp.verify(secret, code, last_step=now // 30, now=now) is None   # already used
    for wrong in ("", "12345", "1234567", "abcdef", None, "000000" if code != "000000" else "111111"):
        assert totp.verify(secret, wrong, now=now) is None
    assert totp.verify(secret, f" {code[:3]} {code[3:]} ", now=now) == now // 30   # spaces as the app shows


def test_the_address_of_the_qr_code():
    address = totp.uri("ABCDEFGH", "IU1BOW", "DX Cluster IU1BOW")
    assert address.startswith("otpauth://totp/DX%20Cluster%20IU1BOW%3AIU1BOW?secret=ABCDEFGH&issuer=DX%20Cluster%20IU1BOW")
    assert "<svg" in totp.qr_svg(address) and "<script" not in totp.qr_svg(address)


def test_recovery_codes_are_different_and_hashed_without_the_dash():
    codes = totp.new_recovery_codes()
    assert len(set(codes)) == totp.RECOVERY_CODES and all(re.fullmatch(r"[a-z2-9]{5}-[a-z2-9]{5}", c) for c in codes)
    assert totp.hash_recovery_code(codes[0]) == totp.hash_recovery_code(codes[0].upper().replace("-", " "))
    assert codes[0] not in totp.hash_recovery_code(codes[0])


# --- turning it on and off ---

def test_the_setup_page_shows_the_qr_code_and_the_key(client, user):
    page = client.get("/account/mfa/setup")
    text = page.get_data(as_text=True)
    assert "<svg" in text and "qr-code" in text and re.search(r"<code[^>]*>[A-Z2-7]{32}</code>", text)
    assert page.headers["Cache-Control"] == "no-store"
    assert "https://" not in text.split("<svg")[1].split("</svg>")[0]       # no external service


def test_turning_it_on_shows_the_recovery_codes_once(client, services, user):
    secret, response = turn_on(client, services)
    text = response.get_data(as_text=True)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    assert len(re.findall(r"<li>[a-z2-9]{5}-[a-z2-9]{5}</li>", text)) == totp.RECOVERY_CODES
    me = services["user_manager"].get_user_by_username("iu1bow")
    assert me.mfa and services["user_manager"].totp_state("iu1bow")[0] == secret
    assert services["user_manager"].recovery_codes_left("iu1bow") == totp.RECOVERY_CODES
    assert re.search(r"<li>[a-z2-9]{5}-", client.get("/account").get_data(as_text=True)) is None
    assert client.get("/account/mfa/setup").status_code == 302          # already on


def test_a_wrong_code_or_password_does_not_turn_it_on(client, services, user):
    page = client.get("/account/mfa/setup").get_data(as_text=True)
    secret = re.search(r"<code[^>]*>([A-Z2-7]+)</code>", page).group(1)
    wrong = "000000" if now_code(secret) != "000000" else "111111"
    assert client.post("/account/mfa/setup", data={"code": wrong, "password": GOOD_PASSWORD}).status_code == 200
    assert client.post("/account/mfa/setup", data={"code": now_code(secret), "password": "not the password 12"}).status_code == 200
    assert client.post("/account/mfa/setup", data={"code": now_code(secret)}).status_code == 200    # password missing
    assert not services["user_manager"].get_user_by_username("iu1bow").mfa


def test_the_setup_needs_a_logged_in_user(client, services):
    assert client.get("/account/mfa/setup").status_code == 302
    assert client.post("/account/mfa/setup", data={"code": "123456"}).status_code == 302


def test_the_login_asks_the_code_after_the_password(client, services, user):
    secret, _ = turn_on(client, services)
    client.get("/logout")
    response = login_as(client, "iu1bow", GOOD_PASSWORD)
    assert response.headers["Location"].endswith("/login/mfa")
    assert client.get("/account").status_code == 302                    # not logged in yet
    assert client.get("/login/mfa").status_code == 200
    assert client.post("/login/mfa", data={"code": next_code(secret)}).status_code == 302
    assert client.get("/account").status_code == 200


def test_a_wrong_code_does_not_log_in_and_after_five_the_password_is_asked_again(client, services, user):
    secret, _ = turn_on(client, services)
    client.get("/logout")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    for _ in range(4):
        assert client.post("/login/mfa", data={"code": "000000"}).status_code == 200
    assert client.post("/login/mfa", data={"code": "000000"}).headers["Location"].endswith("/login")
    assert client.get("/login/mfa").headers["Location"].endswith("/login")
    assert client.post("/login/mfa", data={"code": now_code(secret)}).headers["Location"].endswith("/login")
    assert client.get("/account").status_code == 302


def test_a_code_cannot_be_used_twice(client, services, user):
    secret, _ = turn_on(client, services)         # the code of this moment was used to turn it on
    client.get("/logout")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    assert client.post("/login/mfa", data={"code": now_code(secret)}).status_code == 200      # refused: used already
    assert client.post("/login/mfa", data={"code": next_code(secret)}).status_code == 302
    client.get("/logout")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    assert client.post("/login/mfa", data={"code": next_code(secret)}).status_code == 200      # and not again


def test_a_recovery_code_works_once(client, services, user):
    _, response = turn_on(client, services)
    codes = re.findall(r"<li>([a-z2-9]{5}-[a-z2-9]{5})</li>", response.get_data(as_text=True))
    client.get("/logout")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    assert client.post("/login/mfa", data={"code": codes[0].upper()}).status_code == 302
    assert services["user_manager"].recovery_codes_left("iu1bow") == totp.RECOVERY_CODES - 1
    client.get("/logout")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    assert client.post("/login/mfa", data={"code": codes[0]}).status_code == 200            # used already
    assert client.post("/login/mfa", data={"code": codes[1]}).status_code == 302


def test_the_code_page_needs_the_first_step(client, services):
    assert client.get("/login/mfa").headers["Location"].endswith("/login")
    assert client.post("/login/mfa", data={"code": "123456"}).headers["Location"].endswith("/login")


def test_the_time_to_enter_the_code_is_limited(client, services, user, monkeypatch):
    secret, _ = turn_on(client, services)
    client.get("/logout")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    later = time.time() + 600
    monkeypatch.setattr("lib.web.mfa_routes.time.time", lambda: later)
    assert client.post("/login/mfa", data={"code": next_code(secret)}).headers["Location"].endswith("/login")
    assert client.get("/account").status_code == 302


def test_the_right_password_does_not_clear_the_wrong_codes(client, services, user):
    """Who knows the password cannot try the codes again and again: the failures of the address add up."""
    secret, _ = turn_on(client, services)
    for _ in range(3):
        client.get("/logout")
        login_as(client, "iu1bow", GOOD_PASSWORD)
        for _ in range(4):
            client.post("/login/mfa", data={"code": "000000"})
    client.get("/logout")
    assert login_as(client, "iu1bow", GOOD_PASSWORD).status_code == 429      # the address is blocked, even for the right password
    assert client.post("/login/mfa", data={"code": next_code(secret)}).status_code == 429
    assert client.get("/account").status_code == 302


def test_the_wrong_codes_of_a_user_are_limited_from_any_address(client, services, user):
    secret, _ = turn_on(client, services)
    ctx = client.application.extensions["spiderweb"]
    for _ in range(10):
        ctx.mfa_throttle.failure("iu1bow")                  # failures that came from other addresses
    client.get("/logout")
    login_as(client, "iu1bow", GOOD_PASSWORD)
    assert client.post("/login/mfa", data={"code": next_code(secret)}).status_code == 429


def test_the_pages_with_secrets_are_not_cached(client, services, user):
    page = client.get("/account/mfa/setup")
    assert page.headers["Cache-Control"] == "no-store"
    assert "no-store" not in client.get("/index.html").headers["Cache-Control"]


def test_who_logs_in_with_the_next_page_goes_there_after_the_code(client, services, user):
    secret, _ = turn_on(client, services)
    client.get("/logout")
    client.post("/login?next=/spot", data={"username": "iu1bow", "password": GOOD_PASSWORD})
    response = client.post("/login/mfa", data={"code": next_code(secret)})
    assert response.headers["Location"].endswith("/spot")


def test_turning_it_off_needs_a_code_and_the_password(client, services, user):
    secret, _ = turn_on(client, services)
    for data in ({}, {"code": next_code(secret)}, {"code": "000000", "password": GOOD_PASSWORD},
                 {"code": next_code(secret), "password": "not the password 12"}):
        client.post("/account/mfa/disable", data=data)
        assert services["user_manager"].get_user_by_username("iu1bow").mfa
    client.post("/account/mfa/disable", data={"code": next_code(secret), "password": GOOD_PASSWORD})
    me = services["user_manager"].get_user_by_username("iu1bow")
    assert not me.mfa and services["user_manager"].totp_state("iu1bow") == (None, 0)
    assert services["user_manager"].recovery_codes_left("iu1bow") == 0
    client.get("/logout")
    assert login_as(client, "iu1bow", GOOD_PASSWORD).headers["Location"].endswith("/index.html")


def test_the_administrator_can_turn_it_off_for_a_user(client, services, user):
    turn_on(client, services)
    client.get("/logout")
    make_user(services, "iu1adm", "admin")
    login_as(client, "iu1adm", GOOD_PASSWORD)
    assert "Turn off" in client.get("/admin").get_data(as_text=True)
    assert client.post("/admin/user_mfa_off/iu1bow").status_code == 302
    assert not services["user_manager"].get_user_by_username("iu1bow").mfa


def test_a_normal_user_cannot_turn_it_off_for_others(client, services, user):
    turn_on(client, services)
    client.get("/logout")
    make_user(services, "iu1two")
    login_as(client, "iu1two", GOOD_PASSWORD)
    client.post("/admin/user_mfa_off/iu1bow")
    assert services["user_manager"].get_user_by_username("iu1bow").mfa


def test_the_account_page_offers_the_right_action(client, services, user):
    assert "mfa/setup" in client.get("/account").get_data(as_text=True)
    turn_on(client, services)
    page = client.get("/account").get_data(as_text=True)
    assert "/account/mfa/disable" in page and "mfa/setup" not in page


def test_reloading_the_setup_page_keeps_the_same_key(client, user):
    first = re.search(r"<code[^>]*>([A-Z2-7]+)</code>", client.get("/account/mfa/setup").get_data(as_text=True)).group(1)
    second = re.search(r"<code[^>]*>([A-Z2-7]+)</code>", client.get("/account/mfa/setup").get_data(as_text=True)).group(1)
    assert first == second
