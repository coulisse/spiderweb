"""Validation of config.json, and masking of its secrets in the administration page."""
import copy

MASK = "********"
SECRETS = (("mysql", "passwd"), ("telnet", "telnet_password"))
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


def validate_config(cfg):
    """List of the problems of the configuration; empty if it is valid. Unknown keys are accepted."""
    if not isinstance(cfg, dict):
        return ["the configuration must be a JSON object"]
    errors = []

    mysql = _section(errors, cfg, "mysql")
    for key in ("host", "user", "db"):
        _text(errors, f"mysql.{key}", mysql.get(key), LIMITS["host"])
    _text(errors, "mysql.passwd", mysql.get("passwd"), LIMITS["text"], required=False)

    timer = _section(errors, cfg, "timer")
    interval = timer.get("interval")
    if isinstance(interval, bool) or not isinstance(interval, int) or not MIN_TIMER_MS <= interval <= 3_600_000:
        errors.append(f"timer.interval: a number of milliseconds between {MIN_TIMER_MS} and 3600000")

    _text(errors, "mycallsign", cfg.get("mycallsign"), LIMITS["mycallsign"])
    _text(errors, "mail", cfg.get("mail"), LIMITS["mail"])
    for flag in ("registration_enabled", "websdr_enabled"):
        if flag in cfg and not isinstance(cfg[flag], bool):
            errors.append(f"{flag}: must be true or false")
    hours = cfg.get("session_hours", 12)
    if isinstance(hours, bool) or not isinstance(hours, int) or not 1 <= hours <= MAX_SESSION_HOURS:
        errors.append(f"session_hours: a number of hours between 1 and {MAX_SESSION_HOURS}")
    hops = cfg.get("proxy_hops", 0)
    if isinstance(hops, bool) or not isinstance(hops, int) or not 0 <= hops <= MAX_PROXY_HOPS:
        errors.append(f"proxy_hops: a number of reverse proxies between 0 and {MAX_PROXY_HOPS}")
    if "websdr_url" in cfg:
        _text(errors, "websdr_url", cfg["websdr_url"], LIMITS["websdr_url"], required=False)
        if cfg["websdr_url"] and not cfg["websdr_url"].startswith(("http://", "https://")):
            errors.append("websdr_url: must start with http:// or https://")

    telnet = _section(errors, cfg, "telnet")
    _text(errors, "telnet.telnet_host", telnet.get("telnet_host"), LIMITS["host"])
    port = telnet.get("telnet_port")
    try:
        valid_port = not isinstance(port, bool) and 0 < int(port) < 65536
    except (TypeError, ValueError):
        valid_port = False
    if not valid_port:
        errors.append("telnet.telnet_port: a port between 1 and 65535")
    _text(errors, "telnet.telnet_user", telnet.get("telnet_user"), LIMITS["text"])
    _text(errors, "telnet.telnet_password", telnet.get("telnet_password", ""), LIMITS["text"], required=False)

    menu = _section(errors, cfg, "menu")
    entries = menu.get("menu_list")
    if not isinstance(entries, list):
        errors.append("menu.menu_list: must be a list")
    else:
        for n, entry in enumerate(entries, 1):
            where = f"menu.menu_list[{n}]"
            if not isinstance(entry, dict):
                errors.append(f"{where}: must be an object")
                continue
            _text(errors, f"{where}.label", entry.get("label"), LIMITS["label"])
            if not _safe_link(entry.get("link")) or len(entry["link"]) > LIMITS["link"]:
                errors.append(f"{where}.link: a path starting with / or an http(s) address")
            if "external" in entry and not isinstance(entry["external"], bool):
                errors.append(f"{where}.external: must be true or false")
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
