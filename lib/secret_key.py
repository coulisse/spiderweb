"""Secret key of the sessions and of the CSRF tokens.

It is read from the SPIDERWEB_SECRET_KEY environment variable, or else from a file in local/data
(created with a random value the first time). In this way the sessions survive a restart and
they are valid for all the processes that share the same folder.
"""
import os
import secrets

ENV_VAR = "SPIDERWEB_SECRET_KEY"
KEY_BYTES = 32
MIN_LENGTH = 32


def load_secret_key(path, environ=None):
    environ = os.environ if environ is None else environ
    key = environ.get(ENV_VAR, "").strip()
    if key:
        if len(key) < MIN_LENGTH:
            raise ValueError(f"{ENV_VAR} must be at least {MIN_LENGTH} characters long")
        return key
    try:
        with open(path, encoding="utf-8") as f:
            key = f.read().strip()
        if len(key) >= MIN_LENGTH:
            return key
        flags = os.O_WRONLY | os.O_TRUNC  # the file is there but it is not usable: replace it
    except FileNotFoundError:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    key = secrets.token_hex(KEY_BYTES)
    try:
        fd = os.open(path, flags, 0o600)  # readable only by the owner
    except FileExistsError:  # another process has just created it
        return load_secret_key(path, environ)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key + "\n")
    return key
