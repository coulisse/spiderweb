from flask import Flask, session

from lib.login_throttle import LoginThrottle
from lib.session import SessionInterface


def _app():
    app = Flask(__name__)
    app.config.update(SECRET_KEY="x", SESSION_COOKIE_HTTPONLY=True)
    app.session_interface = SessionInterface()

    @app.route("/")
    def home():
        session["a"] = 1
        return "ok"
    return app


def test_session_cookie_works_over_plain_http_and_is_secure_over_https():
    client = _app().test_client()
    http = client.get("/", base_url="http://example.org").headers["Set-Cookie"]
    https = client.get("/", base_url="https://example.org").headers["Set-Cookie"]

    assert "Secure" not in http and "HttpOnly" in http
    assert "Secure" in https and "HttpOnly" in https


def test_throttle_blocks_after_too_many_failures_and_then_releases():
    now = [0.0]
    throttle = LoginThrottle(max_failures=3, window=100, clock=lambda: now[0])
    for _ in range(2):
        throttle.failure("1.2.3.4")
    assert throttle.retry_after("1.2.3.4") == 0

    throttle.failure("1.2.3.4")
    assert throttle.retry_after("1.2.3.4") == 100
    assert throttle.retry_after("5.6.7.8") == 0  # the others are not affected

    now[0] = 101
    assert throttle.retry_after("1.2.3.4") == 0


def test_a_successful_login_clears_the_failures():
    throttle = LoginThrottle(max_failures=2, window=100)
    throttle.failure("a")
    throttle.success("a")
    throttle.failure("a")
    assert throttle.retry_after("a") == 0
