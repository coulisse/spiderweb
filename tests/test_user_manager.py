import pytest
from flask_login import AnonymousUserMixin

from lib import user_manager
from lib.user_manager import User, UserManager, password_change_required


@pytest.fixture
def users(tmp_path, monkeypatch):
    monkeypatch.setattr(user_manager, "USER_DB_FILE", str(tmp_path / "users.txt"))
    return UserManager()


def test_default_admin_is_created_when_there_is_no_administrator(users):
    users.ensure_admin("admin", "password")

    admin = users.get_user_by_username("admin")
    assert admin.profile == "admin"
    assert admin.must_change_password


def test_default_admin_is_not_recreated_while_another_administrator_exists(users):
    users.add_user("iu1bow", "A-strong-Passw0rd", "admin")

    users.ensure_admin("admin", "password")

    assert users.get_user_by_username("admin") is None


def test_existing_admin_username_is_never_overwritten(users):
    users.add_user("admin", "A-strong-Passw0rd", "user")

    users.ensure_admin("admin", "password")

    assert users.verify_user("admin", "A-strong-Passw0rd").profile == "user"


def _user(must_change):
    return User("admin", "admin", "hash", "admin", must_change)


@pytest.mark.parametrize("endpoint", ["admin_dashboard", "admin_add_user", "admin_update_config"])
def test_administration_is_blocked_until_the_password_is_changed(endpoint):
    assert password_change_required(_user(True), endpoint)
    assert not password_change_required(_user(False), endpoint)


@pytest.mark.parametrize("endpoint", ["change_password", "logout", "spots", "static", None])
def test_other_pages_stay_reachable(endpoint):
    assert not password_change_required(_user(True), endpoint)


def test_anonymous_users_are_left_to_the_login_check():
    assert not password_change_required(AnonymousUserMixin(), "admin_dashboard")
