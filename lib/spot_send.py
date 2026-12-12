"""Spots sent from the web site to the DX cluster, with the telnet login of the node.

The text sent to the cluster is built only from values that are checked here: a callsign, a frequency in a
band of the configuration, a comment of printable ASCII characters. No control character can reach the cluster,
so nobody can add commands to the line.
"""
import asyncio
import re
import threading
import time

from lib.callsign import clean_callsign, valid_callsign
from lib.dxtelnet import send_command

MAX_COMMENT = 30          # a spot line has room for about 30 characters of comment: the callsign of the user takes part of it
REPLY_LIMIT = 200         # characters of the answer of the cluster shown to the user
TIMEOUT = 15              # seconds for the whole operation
# [prefix/]prefix + digit + suffix of 1-4 characters with at least one letter [/portable]:
# IU1BOW, K1A, 3DA0XX, IU1BOW2, 3B8/IU1BOW, IU1BOW/P
DX_CALL = re.compile(r"(?:[A-Z0-9]{1,4}/)?[A-Z0-9]{1,3}[0-9](?=[A-Z0-9]*[A-Z])[A-Z0-9]{1,4}(?:/[A-Z0-9]{1,4})?")
FREQUENCY = re.compile(r"[0-9]{3,6}(?:[.,][0-9]{1,2})?")
PRINTABLE = re.compile(r"[ -~]*")
REFUSED = re.compile(r"sorry|error|invalid|not allowed|must be|unknown|refused|illegal", re.IGNORECASE)


def spotter_callsign(user):
    """The callsign that signs the spots of this user, or None if the user has none."""
    for candidate in (getattr(user, "callsign", None), getattr(user, "username", None)):
        callsign = clean_callsign(candidate)
        if valid_callsign(callsign):
            return callsign
    return None


def max_comment(spotter):
    """Characters left to the user for the comment: ' de CALL' is added to it."""
    return max(0, MAX_COMMENT - len(" de ") - len(spotter))


def valid_dx_call(value):
    return len(value) <= 12 and bool(DX_CALL.fullmatch(value))


def band_of(frequency, bands):
    """Id of the band of the configuration that contains the frequency (kHz), or None."""
    for band in bands:
        if band["min"] <= frequency <= band["max"]:
            return band["id"]
    return None


FIELDS = ("dx_call", "frequency", "comment")


def check_spot(dx_call, frequency, comment, spotter, bands):
    """(command, {}) for the cluster, or (None, {field: what is wrong}) with every wrong field."""
    errors = {}
    dx_call = clean_callsign(dx_call)
    if not valid_dx_call(dx_call):
        errors["dx_call"] = "Enter the callsign of the station you heard, for example IU1BOW or 3B8/IU1BOW."
    text = (frequency or "").strip()
    khz = None
    if not FREQUENCY.fullmatch(text):
        errors["frequency"] = "Enter the frequency in kHz, for example 14074 or 7030.5."
    else:
        khz = float(text.replace(",", "."))
        if band_of(khz, bands) is None:
            errors["frequency"] = "This frequency is not in an amateur band of this site."
    comment = (comment or "").strip()
    if not PRINTABLE.fullmatch(comment):
        errors["comment"] = "The comment can have only letters, numbers and the usual punctuation."
    elif len(comment) > max_comment(spotter):
        errors["comment"] = f"The comment can have at most {max_comment(spotter)} characters."
    if errors:
        return None, errors
    signed = f"{comment} de {spotter}".strip()
    return f"dx {khz:.1f} {dx_call} {signed}", {}


def build_spot(dx_call, frequency, comment, spotter, bands):
    """(command, None) for the cluster, or (None, reason why the spot cannot be sent)."""
    command, errors = check_spot(dx_call, frequency, comment, spotter, bands)
    if errors:
        return None, errors[next(field for field in FIELDS if field in errors)]
    return command, None


class SpotLimiter:
    """Limits for each user and for the whole site, and a repeated spot is refused for a while."""

    def __init__(self, per_user=10, per_user_window=600, site=60, site_window=3600, repeat_window=300,
                 clock=time.monotonic):
        self.limits = {"user": (per_user, per_user_window), "site": (site, site_window)}
        self.repeat_window = repeat_window
        self.clock = clock
        self._times = {}
        self._recent = {}
        self._lock = threading.Lock()

    def _count(self, key, window):
        limit = self.clock() - window
        times = [t for t in self._times.get(key, []) if t > limit]
        self._times[key] = times
        return times

    def check(self, user, spot):
        """Why the spot cannot be sent now, or None."""
        with self._lock:
            for scope, key in (("user", ("user", user)), ("site", ("site",))):
                maximum, window = self.limits[scope]
                times = self._count(key, window)
                if len(times) >= maximum:
                    minutes = -(-int(times[0] + window - self.clock()) // 60) or 1
                    who = "You have sent" if scope == "user" else "This site has sent"
                    return f"{who} too many spots. Try again in {minutes} minute(s)."
            if self.clock() - self._recent.get(spot, -1e9) < self.repeat_window:
                return "This station was spotted on this frequency a few minutes ago."
            return None

    def record(self, user, spot):
        with self._lock:
            now = self.clock()
            self._times.setdefault(("user", user), []).append(now)
            self._times.setdefault(("site",), []).append(now)
            self._recent[spot] = now


def send_to_cluster(telnet, command):
    """Send the command with the telnet login of the node. Return (accepted, text of the answer)."""
    reply = asyncio.run(asyncio.wait_for(
        send_command(telnet["telnet_host"], telnet["telnet_port"], telnet["telnet_user"],
                     telnet.get("telnet_password") or None, command), timeout=TIMEOUT))
    reply = " ".join(reply.split())[:REPLY_LIMIT]
    return not REFUSED.search(reply), reply
