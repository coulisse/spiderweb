import pytest
from flask_login import AnonymousUserMixin

from lib import user_manager
from lib.user_manager import User, UserManager, password_change_required


@pytest.fixture
def users(tmp_path, monkeypatch):
    monkeypatch.setattr(user_manager, "USER_DB_FILE", str(tmp_path / "users.db"))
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


def test_users_are_stored_in_a_private_database(tmp_path, users):
    import os
    assert os.stat(tmp_path / "users.db").st_mode & 0o777 == 0o600


def test_usernames_are_case_insensitive(users):
    users.add_user("IU1BOW", "A-strong-Passw0rd")
    assert users.get_user_by_username("iu1bow").username == "IU1BOW"
    assert users.add_user("iu1bow", "A-strong-Passw0rd") == (False, "User already exists.")
    assert users.verify_user("iu1bow", "A-strong-Passw0rd") is not None


def test_pending_users_cannot_log_in_and_do_not_count_as_administrators(users):
    users.add_user("IU1NEW", "A-strong-Passw0rd", status="pending")
    pending = users.get_user_by_username("IU1NEW")
    assert not pending.is_active and users.count_pending() == 1
    assert users.get_all_users() == [] and [u.username for u in users.pending_users()] == ["IU1NEW"]
    users.approve_user("IU1NEW")
    assert users.get_user_by_username("IU1NEW").is_active


def test_reject_deletes_only_pending_users(users):
    users.add_user("IU1ACT", "A-strong-Passw0rd")
    users.add_user("IU1NEW", "A-strong-Passw0rd", status="pending")
    assert not users.reject_user("IU1ACT") and users.get_user_by_username("IU1ACT")
    assert users.reject_user("IU1NEW") and users.get_user_by_username("IU1NEW") is None


def test_a_user_without_password_cannot_log_in_with_a_password(users):
    users.add_user("IU1GGL", None, source="google")
    assert users.verify_user("IU1GGL", "") is None and users.verify_user("IU1GGL", "None") is None
    assert not users.get_user_by_username("IU1GGL").has_password


def test_identities_are_linked_once_and_follow_the_user(users):
    users.add_user("IU1ONE", None)
    users.add_user("IU1TWO", None)
    assert users.link_identity("IU1ONE", "google", "sub-1")
    assert not users.link_identity("IU1TWO", "google", "sub-1")     # an account is of one user only
    assert users.get_user_by_identity("google", "sub-1").username == "IU1ONE"
    assert users.has_identity("IU1ONE", "google") and not users.has_identity("IU1TWO", "google")
    users.delete_user("IU1ONE")
    assert users.get_user_by_identity("google", "sub-1") is None     # deleted with the user
    assert users.unlink_identity("IU1TWO", "google") is False


def test_users_of_the_old_file_are_imported_once(tmp_path, monkeypatch):
    monkeypatch.setattr(user_manager, "USER_DB_FILE", str(tmp_path / "users.db"))
    (tmp_path / "users.txt").write_text("admin:admin:scrypt:32768:8:1$salt$hash:0\nmario:user:pbkdf2:sha256:1$s$h:1\n\nbroken line\n")
    users = UserManager()
    assert [u.username for u in users.get_all_users()] == ["admin", "mario"]
    assert users.get_user_by_username("mario").must_change_password
    assert users.get_user_by_username("admin").password_hash == "scrypt:32768:8:1$salt$hash"
    assert not (tmp_path / "users.txt").exists() and (tmp_path / "users.txt.migrated").exists()
    users.delete_user("mario")
    (tmp_path / "users.txt").write_text("mario:user:hash:0\n")       # a database in use is not touched again
    assert [u.username for u in UserManager().get_all_users()] == ["admin"]


def test_reset_admin_deletes_the_administrators_only(users, tmp_path):
    users.add_user("iu1adm", "A-strong-Passw0rd", "admin")
    users.add_user("iu1bow", "A-strong-Passw0rd", "user")
    assert user_manager.reset_admin(str(tmp_path / "users.db")) == ["iu1adm"]
    assert [u.username for u in users.get_all_users()] == ["iu1bow"]


def test_a_database_of_an_older_version_gets_the_mfa_column(tmp_path):
    import sqlite3
    path = str(tmp_path / "users.db")
    db = sqlite3.connect(path)
    db.executescript("""CREATE TABLE users (username TEXT PRIMARY KEY COLLATE NOCASE, profile TEXT NOT NULL,
        password_hash TEXT, must_change_password INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'active',
        callsign TEXT, email TEXT, source TEXT NOT NULL DEFAULT 'local', created_at INTEGER NOT NULL);
        INSERT INTO users (username, profile, created_at) VALUES ('iu1bow', 'user', 1);""")
    db.commit()
    db.close()
    manager = UserManager(path)
    assert manager.get_user_by_username("iu1bow").mfa is False
    assert manager.enable_mfa("iu1bow", "JBSWY3DPEHPK3PXP", ["h1"]) and manager.get_user_by_username("iu1bow").mfa is True
    assert manager.totp_state("iu1bow") == ("JBSWY3DPEHPK3PXP", 0)


def test_a_flag_without_a_secret_does_not_lock_the_user(tmp_path):
    import sqlite3
    path = str(tmp_path / "users.db")
    manager = UserManager(path)
    manager.add_user("iu1bow", "a long password 1234", "user")
    db = sqlite3.connect(path)
    db.execute("UPDATE users SET mfa = 1 WHERE username = 'iu1bow'")      # as left by a test version
    db.commit()
    db.close()
    assert UserManager(path).get_user_by_username("iu1bow").mfa is False
