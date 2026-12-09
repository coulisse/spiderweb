"""Requests of registration to the web site, to be approved by an administrator (issue #35).

A request keeps only callsign and email, in local/data/registrations.json, and it is deleted
as soon as the administrator approves or rejects it.
"""
import json
import logging
import os
import re
import secrets
import tempfile
import threading
import time

import lib.constants as CONST

logger = logging.getLogger(__name__)

REGISTRATIONS_FILE = os.path.join(CONST.LOCAL_DATA, "registrations.json")
MAX_PENDING = 100          # a flood of requests must not fill the disk or the admin page
CALLSIGN = re.compile(r"^(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]{3,10}$")
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")


def clean_callsign(value):
    return (value or "").strip().upper()


def valid_callsign(value):
    return bool(CALLSIGN.match(value))


def valid_email(value):
    return len(value) <= 100 and bool(EMAIL.match(value))


class RegistrationManager:
    def __init__(self, path=None):
        self.path = path or REGISTRATIONS_FILE
        self._lock = threading.Lock()

    def _read(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except FileNotFoundError:
            return []
        except json.JSONDecodeError:
            logger.warning("registrations file not valid: ignored")
            return []

    def _write(self, requests):
        folder = os.path.dirname(self.path) or "."
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder)
        with os.fdopen(fd, "w") as f:
            json.dump(requests, f)
        os.replace(tmp, self.path)   # atomic: a crash cannot leave half a file

    def add(self, callsign, email):
        """Store a request. Return False only when there is no room for it."""
        with self._lock:
            requests = self._read()
            if any(r["callsign"] == callsign for r in requests):
                return True      # already waiting: the same answer, nothing new to store
            if len(requests) >= MAX_PENDING:
                logger.warning("too many registration requests waiting")
                return False
            requests.append({"id": secrets.token_hex(8), "callsign": callsign, "email": email, "time": int(time.time())})
            self._write(requests)
            return True

    def pending(self):
        with self._lock:
            return sorted(self._read(), key=lambda r: r["time"])

    def take(self, request_id):
        """Remove a request from the list and return it (None if it does not exist)."""
        with self._lock:
            requests = self._read()
            found = [r for r in requests if r["id"] == request_id]
            if found:
                self._write([r for r in requests if r["id"] != request_id])
            return found[0] if found else None
