# lib/user_manager.py
"""The users of the web site, in a SQLite database (local/data/users.db).

A user can have a password, a linked identity of an external provider (Google), or both.
A user whose registration is not approved yet has the status 'pending': it cannot log in.
Before v2.6 the users were in local/data/users.txt: that file is imported the first time and kept as
users.txt.migrated.
"""
import contextlib
import hashlib
import hmac
import logging
import os
import sqlite3
import time

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from lib import env_config
from lib.password_policy import check_password

logger = logging.getLogger(__name__)

USER_DB_FILE = 'local/data/users.db'
LEGACY_USER_FILE = 'users.txt'   # in the same folder of the database

PROFILES = ("user", "admin")
ACTIVE = "active"
PENDING = "pending"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY COLLATE NOCASE,
    profile TEXT NOT NULL,
    password_hash TEXT,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',
    callsign TEXT,
    email TEXT,
    source TEXT NOT NULL DEFAULT 'local',
    created_at INTEGER NOT NULL,
    mfa INTEGER NOT NULL DEFAULT 0,
    totp_secret TEXT,
    totp_step INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS recovery_codes (
    username TEXT NOT NULL COLLATE NOCASE REFERENCES users(username) ON DELETE CASCADE ON UPDATE CASCADE,
    code_hash TEXT NOT NULL,
    PRIMARY KEY (username, code_hash)
);
CREATE TABLE IF NOT EXISTS identities (
    provider TEXT NOT NULL,
    subject TEXT NOT NULL,
    username TEXT NOT NULL COLLATE NOCASE REFERENCES users(username) ON DELETE CASCADE ON UPDATE CASCADE,
    PRIMARY KEY (provider, subject)
);
"""


class User(UserMixin):
    def __init__(self, id, username, password_hash, profile, must_change_password=False,
                 status=ACTIVE, callsign=None, email=None, source="local", created_at=0, mfa=False):
        self.id = id # Corresponds to username for simplicity
        self.username = username
        self.password_hash = password_hash   # None for who logs in only with an external provider
        self.profile = profile
        self.must_change_password = must_change_password
        self.status = status
        self.callsign = callsign
        self.email = email
        self.source = source
        self.created_at = created_at
        self.mfa = mfa    # two-step verification: after the password (or Google) a code of the authenticator app

    @property
    def is_active(self):
        """A user waiting for the approval of the registration cannot log in."""
        return self.status == ACTIVE

    @property
    def has_password(self):
        return bool(self.password_hash)

    def session_fingerprint(self):
        """Changes when the password changes: the sessions opened before are not valid any more."""
        return hashlib.sha256(f"{self.password_hash or ''}:{self.status}".encode()).hexdigest()[:24]

    def get_id(self):
        # the usernames cannot contain ':'
        return f"{self.id}:{self.session_fingerprint()}"


def password_change_required(user, endpoint):
    """True if the user must change the password before using this endpoint."""
    return bool(endpoint and endpoint.startswith("admin")
                and user.is_authenticated and user.must_change_password)


def _user(row):
    return User(row["username"], row["username"], row["password_hash"], row["profile"],
                bool(row["must_change_password"]), row["status"], row["callsign"], row["email"],
                row["source"], row["created_at"], bool(row["mfa"]))


class UserManager:
    def __init__(self, path=None):
        self.path = path or USER_DB_FILE
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        if not os.path.exists(self.path):
            # readable only by its owner
            os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        with self._db() as db:
            db.executescript(SCHEMA)
            columns = [column[1] for column in db.execute("PRAGMA table_info(users)")]
            for name, definition in (("mfa", "INTEGER NOT NULL DEFAULT 0"), ("totp_secret", "TEXT"),
                                     ("totp_step", "INTEGER NOT NULL DEFAULT 0"), ("cluster_password", "TEXT")):
                if name not in columns:
                    db.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")    # database of an older version
            db.execute("UPDATE users SET mfa = 0 WHERE mfa = 1 AND totp_secret IS NULL")   # nothing to check: not a lock
        self._import_legacy_file()

    @contextlib.contextmanager
    def _db(self):
        """A connection for one operation: committed if it ends well, always closed."""
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def _import_legacy_file(self):
        """Users of the old format user:profile:hash:must_change_password, imported once."""
        legacy = os.path.join(os.path.dirname(self.path), LEGACY_USER_FILE)
        if not os.path.exists(legacy):
            return
        with self._db() as db:
            if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                return   # the database is already in use: the old file is not imported
            count = 0
            with open(legacy) as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        main_data, must_change = line.rsplit(':', 1)
                        username, profile, password_hash = main_data.split(':', 2)
                    except ValueError:
                        logger.warning("Malformed line in the old user file: ignored")
                        continue
                    db.execute("INSERT OR IGNORE INTO users (username, profile, password_hash, must_change_password,"
                               " created_at) VALUES (?, ?, ?, ?, ?)",
                               (username, profile, password_hash, 1 if must_change == '1' else 0, int(time.time())))
                    count += 1
        try:
            os.replace(legacy, legacy + ".migrated")
        except OSError as e:
            logger.warning(f"Old user file not renamed: {e}")
        logger.info(f"{count} user(s) imported from {legacy}")

    # ---- reading
    def get_user_by_id(self, user_id):
        """The user of a session: the id is 'username:fingerprint of the password', see User.get_id."""
        username, _, fingerprint = str(user_id).partition(":")
        user = self.get_user_by_username(username)
        if user and fingerprint and hmac.compare_digest(fingerprint, user.session_fingerprint()):
            return user
        return None

    def get_user_by_username(self, username):
        with self._db() as db:
            row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return _user(row) if row else None

    def get_all_users(self, status=ACTIVE):
        """The users with this status (default: the active ones); status None for all."""
        sql, params = "SELECT * FROM users", ()
        if status:
            sql, params = sql + " WHERE status = ?", (status,)
        with self._db() as db:
            return [_user(row) for row in db.execute(sql + " ORDER BY username", params)]

    def verify_user(self, username, password):
        """The user if the password is right, whatever its status (see User.is_active)."""
        user = self.get_user_by_username(username)
        if user and user.has_password and check_password_hash(user.password_hash, password):
            logger.info(f"Login successful for user: {username}")
            return user
        logger.warning(f"Login attempt failed for user: {username}")
        return None

    # ---- changes
    def add_user(self, username, password, profile="user", must_change_password=False,
                 status=ACTIVE, callsign=None, email=None, source="local"):
        """Create a user. The password can be None: the user will log in with an external provider."""
        hashed = generate_password_hash(password) if password else None
        try:
            with self._db() as db:
                db.execute("INSERT INTO users (username, profile, password_hash, must_change_password, status,"
                           " callsign, email, source, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (username, profile, hashed, 1 if must_change_password else 0, status, callsign,
                            email, source, int(time.time())))
        except sqlite3.IntegrityError:
            logger.warning(f"Attempt to add existing user: {username}")
            return False, "User already exists."
        logger.info(f"User '{username}' added successfully.")
        return True, "User added successfully."

    def ensure_admin(self, username, password):
        """Create the default administrator, only if there is no administrator at all."""
        if any(user.profile == "admin" for user in self.get_all_users()):
            return
        logger.warning(f"No administrator found: creating the default user '{username}'.")
        success, message = self.add_user(username, password, "admin", must_change_password=True)
        if not success:
            logger.error(f"Error creating default admin user: {message}")

    def apply_admin_password_from_environment(self, username, log=logger):
        """With SPIDERWEB_ADMINPASSWORD set, that is the password of the administrator and it is not asked to change.

        A password that the policy refuses is ignored. It is stored only if it differs from the current one."""
        password = env_config.admin_password()
        if password is None:
            return
        if check_password(password, username):
            # literal text: nothing that comes from the password goes into the log
            log.error("SPIDERWEB_ADMINPASSWORD ignored: it does not respect the password rules.")
            return
        user = self.get_user_by_username(username)
        if user is None:
            self.add_user(username, password, "admin")
        elif not (user.has_password and check_password_hash(user.password_hash, password)):
            self.update_user_password(username, password)
        else:
            self._update(username, "must_change_password = ?", (0,), "Admin user not found", "")
        log.info("Administrator '%s' set up from the environment.", username)

    def _update(self, username, assignments, values, missing, ok):
        with self._db() as db:
            cursor = db.execute(f"UPDATE users SET {assignments} WHERE username = ?", (*values, username))  # nosec B608
        if cursor.rowcount == 0:
            logger.warning(f"{missing}: {username}")
            return False, "User not found."
        return True, ok

    def update_user_password(self, username, new_password, must_change_password=False):
        success, message = self._update(
            username, "password_hash = ?, must_change_password = ?",
            (generate_password_hash(new_password), 1 if must_change_password else 0),
            "Attempt to change password for non-existent user", "Password updated successfully.")
        if success:
            logger.info(f"Password for user '{username}' updated successfully.")
        return success, message

    def update_user_profile(self, username, new_profile):
        if new_profile not in PROFILES:
            return False, "Unknown profile."
        success, message = self._update(username, "profile = ?", (new_profile,),
                                        "Attempt to change profile for non-existent user", "Profile updated successfully.")
        if success:
            logger.info(f"Profile for user '{username}' updated successfully to '{new_profile}'.")
        return success, message

    def delete_user(self, username):
        with self._db() as db:
            cursor = db.execute("DELETE FROM users WHERE username = ?", (username,))
        if cursor.rowcount == 0:
            logger.warning(f"Attempt to delete non-existent user: {username}")
            return False, "User not found."
        logger.info(f"User '{username}' deleted successfully.")
        return True, "User deleted successfully."

    # ---- registrations waiting for the approval
    def pending_users(self):
        return sorted(self.get_all_users(PENDING), key=lambda user: user.created_at)

    def count_pending(self):
        with self._db() as db:
            return db.execute("SELECT count(*) FROM users WHERE status = ?", (PENDING,)).fetchone()[0]

    def approve_user(self, username):
        """Activate a registration; the email of the request is not needed any more."""
        success, message = self._update(username, "status = ?, email = NULL", (ACTIVE,),
                                        "Attempt to approve non-existent user", "User approved.")
        return success, message

    def reject_user(self, username):
        """Delete a registration that is still waiting; a user already active is never deleted here."""
        with self._db() as db:
            cursor = db.execute("DELETE FROM users WHERE username = ? AND status = ?", (username, PENDING))
        return cursor.rowcount > 0

    def purge_pending(self, max_age_seconds):
        """Delete the requests waiting for longer than max_age_seconds. Return how many."""
        with self._db() as db:
            cursor = db.execute("DELETE FROM users WHERE status = ? AND created_at < ?",
                                (PENDING, int(time.time()) - max_age_seconds))
        return cursor.rowcount

    # ---- identities of external providers
    def get_user_by_identity(self, provider, subject):
        with self._db() as db:
            row = db.execute("SELECT u.* FROM users u JOIN identities i ON i.username = u.username"
                             " WHERE i.provider = ? AND i.subject = ?", (provider, subject)).fetchone()
        return _user(row) if row else None

    def link_identity(self, username, provider, subject):
        """Link the account of a provider to a user. False if it is already linked to somebody."""
        try:
            with self._db() as db:
                db.execute("INSERT INTO identities (provider, subject, username) VALUES (?, ?, ?)",
                           (provider, subject, username))
        except sqlite3.IntegrityError:
            return False
        return True

    def unlink_identity(self, username, provider):
        with self._db() as db:
            cursor = db.execute("DELETE FROM identities WHERE username = ? AND provider = ?", (username, provider))
        return cursor.rowcount > 0

    def enable_mfa(self, username, secret, recovery_hashes, step=0):
        """Turn on the two-step verification with the secret of the app; replaces the recovery codes."""
        with self._db() as db:
            cursor = db.execute("UPDATE users SET mfa = 1, totp_secret = ?, totp_step = ? WHERE username = ?",
                                (secret, step, username))
            db.execute("DELETE FROM recovery_codes WHERE username = ?", (username,))
            db.executemany("INSERT OR IGNORE INTO recovery_codes (username, code_hash) VALUES (?, ?)",
                           [(username, code_hash) for code_hash in recovery_hashes])
        return cursor.rowcount > 0

    def disable_mfa(self, username):
        """Turn off the two-step verification: the secret and the recovery codes are deleted."""
        with self._db() as db:
            cursor = db.execute("UPDATE users SET mfa = 0, totp_secret = NULL, totp_step = 0 WHERE username = ?",
                                (username,))
            db.execute("DELETE FROM recovery_codes WHERE username = ?", (username,))
        return cursor.rowcount > 0

    # ---- the password that the user has on the DX cluster, to send spots in the name of the user
    def _fernet(self):
        """Encrypts with a key saved next to the database (readable only by its owner): a copy of the database
        alone does not show the passwords."""
        from cryptography.fernet import Fernet
        key_path = os.path.splitext(self.path)[0] + ".key"
        if not os.path.exists(key_path):
            fd = os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(Fernet.generate_key())
        with open(key_path, "rb") as handle:
            return Fernet(handle.read().strip())

    def set_cluster_password(self, username, password):
        token = self._fernet().encrypt(password.encode("utf-8")).decode("ascii")
        with self._db() as db:
            cursor = db.execute("UPDATE users SET cluster_password = ? WHERE username = ?", (token, username))
        return cursor.rowcount > 0

    def cluster_password(self, username):
        """The saved password of the user on the cluster, or None (also if it cannot be decrypted)."""
        from cryptography.fernet import InvalidToken
        with self._db() as db:
            row = db.execute("SELECT cluster_password FROM users WHERE username = ?", (username,)).fetchone()
        if not row or not row["cluster_password"]:
            return None
        try:
            return self._fernet().decrypt(row["cluster_password"].encode("ascii")).decode("utf-8")
        except InvalidToken:
            logger.warning(f"The saved cluster password of '{username}' cannot be decrypted: it is ignored.")
            return None

    def forget_cluster_password(self, username):
        with self._db() as db:
            cursor = db.execute("UPDATE users SET cluster_password = NULL WHERE username = ?", (username,))
        return cursor.rowcount > 0

    def totp_state(self, username):
        """(secret, last step used) of the user, or (None, 0)."""
        with self._db() as db:
            row = db.execute("SELECT totp_secret, totp_step FROM users WHERE username = ?", (username,)).fetchone()
        return (row["totp_secret"], row["totp_step"]) if row else (None, 0)

    def use_totp_step(self, username, step):
        """Remember that the code of this step has been used; False if the same or a later one was used already."""
        with self._db() as db:
            cursor = db.execute("UPDATE users SET totp_step = ? WHERE username = ? AND totp_step < ?",
                                (step, username, step))
        return cursor.rowcount > 0

    def use_recovery_code(self, username, code_hash):
        """Use a recovery code: it works only once."""
        with self._db() as db:
            cursor = db.execute("DELETE FROM recovery_codes WHERE username = ? AND code_hash = ?",
                                (username, code_hash))
        return cursor.rowcount > 0

    def recovery_codes_left(self, username):
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM recovery_codes WHERE username = ?", (username,)).fetchone()[0]

    def has_identity(self, username, provider):
        with self._db() as db:
            return db.execute("SELECT 1 FROM identities WHERE username = ? AND provider = ?",
                              (username, provider)).fetchone() is not None


def reset_admin(path=None):
    """Delete the administrators: at the next start of the application `admin` is created again with the
    initial password. For who has forgotten the password and has no other administrator."""
    manager = UserManager(path)
    names = [user.username for user in manager.get_all_users() if user.profile == "admin"]
    for name in names:
        manager.delete_user(name)
    return names


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--reset-admin"]:
        deleted = reset_admin()
        print(f"Administrators deleted: {', '.join(deleted) or 'none'}. "
              "Start the application: 'admin' is created with the initial password.")
    else:
        print("usage: python -m lib.user_manager --reset-admin")
