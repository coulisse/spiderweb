import pytest

from lib.forms import UserForm
from lib.password_policy import check_password
from lib.user_manager import PROFILES


@pytest.mark.parametrize("password", [
    "correct horse battery staple",
    "tre cavalli bianchi sul prato",
    "Zebra-Quilt-Marble-7-Lantern",
    "perché è così: àèìòù passphrase",
])
def test_long_passwords_are_accepted_without_composition_rules(password):
    assert check_password(password) is None


@pytest.mark.parametrize("password", ["Sh0rt!pw", "Aa1!Aa1!Aa1!Aa", ""])
def test_short_passwords_are_refused(password):
    assert "at least 15" in check_password(password)


@pytest.mark.parametrize("password", ["passwordpassword", "PasswordPassword", "1234567890123456", "abcdefghijklmnop", "aaaaaaaaaaaaaaaa"])
def test_common_or_trivial_passwords_are_refused(password):
    assert check_password(password) is not None


def test_password_containing_the_username_is_refused():
    assert "username" in check_password("my-iu1bow-secret-phrase", "IU1BOW")
    assert check_password("my-iu1bow-secret-phrase", "other") is None


def test_too_long_password_is_refused():
    assert "at most" in check_password("x-y-z-" * 30)


def test_unknown_profiles_do_not_exist():
    assert PROFILES == ("user", "admin")


@pytest.mark.parametrize("name,valid", [("iu1bow", True), ("a.b-c_d", True), ("abc", False), ("ab:cd", False),
                                        ("with space", False), ("x" * 21, False)])
def test_username_rules(name, valid):
    from flask import Flask
    app = Flask(__name__)
    app.config.update(SECRET_KEY="x", WTF_CSRF_ENABLED=False)
    with app.test_request_context(method="POST", data={"username": name, "password": "correct horse battery staple", "profile": "user"}):
        form = UserForm()
        assert form.validate() is valid
