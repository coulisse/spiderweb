"""Secret keys of the sessions and of the CSRF tokens, with periodic rotation.

The keys are saved in a file in local/data (readable only by the owner), newest first. A new key is
created every ROTATE_DAYS days and the old ones stay valid for as long as a session signed with them
can still be alive, so nobody is logged out by a rotation (Flask accepts the old keys as
SECRET_KEY_FALLBACKS). The sessions survive a restart, and they are valid for all the processes that
share the same folder.

With the SPIDERWEB_SECRET_KEY environment variable the key is fixed: it is not saved and not rotated.
"""
import json
import os
import secrets
import tempfile
import time

ENV_VAR = "SPIDERWEB_SECRET_KEY"
KEY_BYTES = 32
MIN_LENGTH = 32
ROTATE_DAYS = 30
DAY = 86400


class KeyRing:
    def __init__(self, path, rotate_days=ROTATE_DAYS, environ=None, clock=time.time):
        self.path = path
        self.rotate_seconds = rotate_days * DAY
        self.clock = clock
        environ = os.environ if environ is None else environ
        self.fixed = environ.get(ENV_VAR, "").strip()
        if self.fixed and len(self.fixed) < MIN_LENGTH:
            raise ValueError(f"{ENV_VAR} must be at least {MIN_LENGTH} characters long")
        self.keys = [] if self.fixed else self._load()  # [{"key": ..., "created": ...}], newest first
        if not self.fixed and not self.keys:
            self._add_key()

    @property
    def current(self):
        return self.fixed or self.keys[0]["key"]

    @property
    def fallbacks(self):
        return [] if self.fixed else [k["key"] for k in self.keys[1:]]

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                keys = json.load(f)["keys"]
            keys = [k for k in keys if len(k.get("key", "")) >= MIN_LENGTH and isinstance(k.get("created"), (int, float))]
            return sorted(keys, key=lambda k: -k["created"])
        except (FileNotFoundError, ValueError, KeyError, TypeError, AttributeError):
            return []

    def _save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path) or ".", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"keys": self.keys}, f)
        os.chmod(tmp, 0o600)  # readable only by the owner
        os.replace(tmp, self.path)

    def _add_key(self):
        self.keys.insert(0, {"key": secrets.token_hex(KEY_BYTES), "created": self.clock()})
        self._save()

    def rotate_if_due(self, session_seconds):
        """Creates a new key when the current one is old, and forgets the keys no session can use any more.
        Returns True if the keys changed."""
        if self.fixed:
            return False
        now = self.clock()
        changed = False
        if now - self.keys[0]["created"] >= self.rotate_seconds:
            self._add_key()
            changed = True
        # a key signed sessions until the next key was created, and those sessions last session_seconds
        kept = [self.keys[0]]
        for newer, key in zip(self.keys, self.keys[1:]):
            if now < newer["created"] + session_seconds + DAY:  # one day of margin
                kept.append(key)
        if len(kept) != len(self.keys):
            self.keys = kept
            self._save()
            changed = True
        return changed
