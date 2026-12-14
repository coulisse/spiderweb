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
from lib.dxtelnet import PASSWORD_REFUSED, ClusterLoginError, send_command, send_command_as_user

MAX_COMMENT = 30          # a spot line has room for about 30 characters of comment
REPLY_LIMIT = 200         # characters of the answer of the cluster shown to the user
TIMEOUT = 15              # seconds for the whole operation
# [prefix/]prefix + digit + suffix of 1-4 characters with at least one letter [/portable]:
# IU1BOW, K1A, 3DA0XX, IU1BOW2, 3B8/IU1BOW, IU1BOW/P
DX_CALL = re.compile(r"(?:[A-Z0-9]{1,4}/)?[A-Z0-9]{1,3}[0-9](?=[A-Z0-9]*[A-Z])[A-Z0-9]{1,4}(?:/[A-Z0-9]{1,4})?")
FREQUENCY = re.compile(r"[0-9]{3,6}(?:[.,][0-9]{1,2})?")
PRINTABLE = re.compile(r"[ -~]*")
CLUSTER_PASSWORD = re.compile(r"[!-~]{1,50}")     # printable ASCII, no spaces: it goes on one line to the cluster
REFUSED = re.compile(r"sorry|error|invalid|not allowed|must be|unknown|refused|illegal", re.IGNORECASE)


def spotter_callsign(user):
    """The callsign that signs the spots of this user, or None if the user has none."""
    for candidate in (getattr(user, "callsign", None), getattr(user, "username", None)):
        callsign = clean_callsign(candidate)
        if valid_callsign(callsign):
            return callsign
    return None


def valid_dx_call(value):
    return len(value) <= 12 and bool(DX_CALL.fullmatch(value))


def band_of(frequency, bands):
    """Id of the band of the configuration that contains the frequency (kHz), or None."""
    for band in bands:
        if band["min"] <= frequency <= band["max"]:
            return band["id"]
    return None


FIELDS = ("dx_call", "frequency", "comment")


def check_spot(dx_call, frequency, comment, bands):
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
    elif len(comment) > MAX_COMMENT:
        errors["comment"] = f"The comment can have at most {MAX_COMMENT} characters."
    if errors:
        return None, errors
    return f"dx {khz:.1f} {dx_call} {comment}".strip(), {}


def build_spot(dx_call, frequency, comment, bands):
    """(command, None) for the cluster, or (None, reason why the spot cannot be sent)."""
    command, errors = check_spot(dx_call, frequency, comment, bands)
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


def check_cluster_password(password):
    """Why the password cannot be sent to the cluster, or None. A line break would add a command to the line."""
    if not CLUSTER_PASSWORD.fullmatch(password):
        return "The password can have up to 50 letters, numbers and punctuation marks, without spaces."
    return None


def login_problem(text):
    """What to tell the user when the cluster did not let them in."""
    low = text.lower()
    if "another port" in low:
        return "You are already connected to the cluster with your callsign. Close that connection and try again."
    if "password" in low:
        return text
    return f"The cluster did not let you in: {text}"


def send_to_cluster(telnet, command, login=None):
    """Send the command to the cluster. login is None for the telnet login of the node, or (callsign, password)
    for the login of the user (the password is None if the cluster does not ask it).
    Return (accepted, text of the answer)."""
    host, port = telnet["telnet_host"], telnet["telnet_port"]
    if login is None:
        work = send_command(host, port, telnet["telnet_user"], telnet.get("telnet_password") or None, command)
    else:
        work = send_command_as_user(host, port, login[0], login[1], command)
    try:
        reply = asyncio.run(asyncio.wait_for(work, timeout=TIMEOUT))
    except ClusterLoginError as e:
        return False, login_problem(str(e))
    reply = " ".join(reply.split())[:REPLY_LIMIT]
    return not REFUSED.search(reply), reply
