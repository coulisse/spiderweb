"""What the configuration says about registrations and logins."""

REGISTRATION_MODES = ("off", "approval", "open")
PENDING_DAYS = 7   # a request that nobody approves is deleted after these days
MAX_PENDING = 100  # a flood of requests must not fill the database or the admin page


def registration_mode(cfg):
    """'off' (default), 'approval' (an administrator approves) or 'open' (active at once).

    The key registration_enabled of the first v2.6 builds is read as 'approval'."""
    cfg = cfg or {}
    mode = cfg.get("registration_mode")
    if mode in REGISTRATION_MODES:
        return mode
    return "approval" if mode is None and cfg.get("registration_enabled") is True else "off"


def google_login(cfg):
    """The settings of the login with Google (a dict); empty if the login is not configured."""
    section = (cfg or {}).get("google_login")
    return section if isinstance(section, dict) else {}


def google_login_enabled(cfg):
    """The login with Google is optional: it is active only if enabled and with id and secret."""
    section = google_login(cfg)
    return section.get("enabled") is True and bool(section.get("client_id")) and bool(section.get("client_secret"))


def google_login_available(cfg, request):
    """Show the button of Google: enabled, and the visitor uses https (or localhost): Google refuses plain http."""
    host = (request.host or "").split(":")[0]
    return google_login_enabled(cfg) and (request.is_secure or host in ("localhost", "127.0.0.1"))


def spot_send_as_user(cfg):
    """The spots are sent with the callsign of the user (a login of the user on the cluster), not with the login of the node."""
    return (cfg or {}).get("spot_send_as_user") is True


def spot_send_enabled(cfg):
    """Sending spots to the cluster from the web is off unless the sysop turns it on (spot_send_enabled)."""
    return (cfg or {}).get("spot_send_enabled") is True
