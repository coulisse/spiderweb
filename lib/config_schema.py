"""Validation of config.json, and masking of its secrets in the administration page."""
import copy

from lib.settings import REGISTRATION_MODES

MASK = "********"
SECRETS = (("mysql", "passwd"), ("telnet", "telnet_password"), ("google_login", "client_secret"))
LIMITS = {"mycallsign": 20, "mail": 100, "websdr_url": 500, "label": 50, "link": 300, "host": 255, "text": 100}
MIN_TIMER_MS = 1000
MAX_PROXY_HOPS = 5
MAX_SESSION_HOURS = 720


def _text(errors, where, value, maxlen, required=True):
    if not isinstance(value, str):
        errors.append(f"{where}: must be a text")
    elif required and not value.strip():
        errors.append(f"{where}: must not be empty")
    elif len(value) > maxlen:
        errors.append(f"{where}: at most {maxlen} characters")


def _section(errors, cfg, name):
    value = cfg.get(name)
    if not isinstance(value, dict):
        errors.append(f"{name}: missing or not an object")
        return {}
    return value


def _safe_link(link):
    return isinstance(link, str) and (link.startswith("/") and not link.startswith("//") or link.startswith(("http://", "https://")))


def _whole_number(value, low, high):
    return not isinstance(value, bool) and isinstance(value, int) and low <= value <= high


def _check_database(errors, cfg):
    mysql = _section(errors, cfg, "mysql")
    for key in ("host", "user", "db"):
        _text(errors, f"mysql.{key}", mysql.get(key), LIMITS["host"])
    _text(errors, "mysql.passwd", mysql.get("passwd"), LIMITS["text"], required=False)


def _check_site(errors, cfg):
    """Timer, names and the other settings of the site."""
    timer = _section(errors, cfg, "timer")
    if not _whole_number(timer.get("interval"), MIN_TIMER_MS, 3_600_000):
        errors.append(f"timer.interval: a number of milliseconds between {MIN_TIMER_MS} and 3600000")

    _text(errors, "mycallsign", cfg.get("mycallsign"), LIMITS["mycallsign"])
    _text(errors, "mail", cfg.get("mail"), LIMITS["mail"])
    for flag in ("registration_enabled", "websdr_enabled", "spot_send_enabled", "spot_send_as_user"):
        if flag in cfg and not isinstance(cfg[flag], bool):
            errors.append(f"{flag}: must be true or false")
    if cfg.get("registration_mode", "off") not in REGISTRATION_MODES:
        errors.append("registration_mode: must be off, approval or open")
    if not _whole_number(cfg.get("session_hours", 12), 1, MAX_SESSION_HOURS):
        errors.append(f"session_hours: a number of hours between 1 and {MAX_SESSION_HOURS}")
    if not _whole_number(cfg.get("proxy_hops", 0), 0, MAX_PROXY_HOPS):
        errors.append(f"proxy_hops: a number of reverse proxies between 0 and {MAX_PROXY_HOPS}")
    if "websdr_url" in cfg:
        url = cfg["websdr_url"]
        _text(errors, "websdr_url", url, LIMITS["websdr_url"], required=False)
        if isinstance(url, str) and url and not url.startswith(("http://", "https://")):
            errors.append("websdr_url: must start with http:// or https://")


def _valid_port(port):
    try:
        return not isinstance(port, bool) and 0 < int(port) < 65536
    except (TypeError, ValueError):
        return False


def _check_telnet(errors, cfg):
    telnet = _section(errors, cfg, "telnet")
    _text(errors, "telnet.telnet_host", telnet.get("telnet_host"), LIMITS["host"])
    if not _valid_port(telnet.get("telnet_port")):
        errors.append("telnet.telnet_port: a port between 1 and 65535")
    _text(errors, "telnet.telnet_user", telnet.get("telnet_user"), LIMITS["text"])
    _text(errors, "telnet.telnet_password", telnet.get("telnet_password", ""), LIMITS["text"], required=False)


def _check_google_login(errors, cfg):
    """Optional section: the login with Google. With enabled = true it needs the id and the secret of the client."""
    if "google_login" not in cfg:
        return
    section = cfg["google_login"]
    if not isinstance(section, dict):
        errors.append("google_login: must be an object")
        return
    if "enabled" in section and not isinstance(section["enabled"], bool):
        errors.append("google_login.enabled: must be true or false")
    for key in ("client_id", "client_secret", "redirect_uri"):
        _text(errors, f"google_login.{key}", section.get(key, ""), LIMITS["link"], required=False)
    if section.get("enabled") is True:
        for key in ("client_id", "client_secret"):
            if not section.get(key):
                errors.append(f"google_login.{key}: needed when the login with Google is enabled")
    redirect = section.get("redirect_uri")
    if isinstance(redirect, str) and redirect and not _safe_redirect(redirect):
        errors.append("google_login.redirect_uri: an https address (http only for localhost) ending with /auth/google/callback")


def _safe_redirect(url):
    return url.endswith("/auth/google/callback") and (
        url.startswith("https://") or url.startswith(("http://localhost", "http://127.0.0.1")))


def _check_menu_entry(errors, where, entry):
    if not isinstance(entry, dict):
        errors.append(f"{where}: must be an object")
        return
    _text(errors, f"{where}.label", entry.get("label"), LIMITS["label"])
    if not _safe_link(entry.get("link")) or len(entry["link"]) > LIMITS["link"]:
        errors.append(f"{where}.link: a path starting with / or an http(s) address")
    if "external" in entry and not isinstance(entry["external"], bool):
        errors.append(f"{where}.external: must be true or false")


def _check_menu(errors, cfg):
    entries = _section(errors, cfg, "menu").get("menu_list")
    if not isinstance(entries, list):
        errors.append("menu.menu_list: must be a list")
        return
    for n, entry in enumerate(entries, 1):
        _check_menu_entry(errors, f"menu.menu_list[{n}]", entry)


def validate_config(cfg):
    """List of the problems of the configuration; empty if it is valid. Unknown keys are accepted."""
    if not isinstance(cfg, dict):
        return ["the configuration must be a JSON object"]
    errors = []
    for check in (_check_database, _check_site, _check_telnet, _check_menu, _check_google_login):
        check(errors, cfg)
    return errors


def mask_secrets(cfg):
    """A copy of the configuration without the passwords, to show it in the administration page."""
    masked = copy.deepcopy(cfg)
    for section, key in SECRETS:
        if isinstance(masked.get(section), dict) and masked[section].get(key):
            masked[section][key] = MASK
    return masked


def restore_secrets(new_cfg, old_cfg):
    """Puts back the stored passwords where the edited configuration still has the mask."""
    if not isinstance(new_cfg, dict) or not isinstance(old_cfg, dict):
        return new_cfg
    for section, key in SECRETS:
        if isinstance(new_cfg.get(section), dict) and new_cfg[section].get(key) == MASK:
            new_cfg[section][key] = (old_cfg.get(section) or {}).get(key, "")
    return new_cfg
