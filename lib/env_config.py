"""Configuration from environment variables (Docker): they override config.json.

A variable that is set wins over the file, is saved in it (so removing the variable later keeps a working
config.json) and the matching field of the administration page is read-only while the variable is set.
"""
import copy
import logging
import os

from lib.config_schema import validate_config

logger = logging.getLogger(__name__)

ADMIN_PASSWORD_VAR = "SPIDERWEB_ADMINPASSWORD"


def _integer(text):
    return int(text.strip())


# variable -> (path in config.json, converter); SPIDERWEB_INTERVALL is the spelling of the issue, accepted too
VARIABLES = {
    "SPIDERWEB_DB_HOSTNAME": (("mysql", "host"), str),
    "SPIDERWEB_DB_NAME": (("mysql", "db"), str),
    "SPIDERWEB_DB_USER": (("mysql", "user"), str),
    "SPIDERWEB_DB_PASSWORD": (("mysql", "passwd"), str),
    "SPIDERWEB_INTERVAL": (("timer", "interval"), _integer),
    "SPIDERWEB_INTERVALL": (("timer", "interval"), _integer),
    "SPIDERWEB_CLUSTER_CALLSIGN": (("mycallsign",), str),
    "SPIDERWEB_CLUSTER_EMAIL": (("mail",), str),
    "SPIDERWEB_TELNET_HOST": (("telnet", "telnet_host"), str),
    "SPIDERWEB_TELNET_PORT": (("telnet", "telnet_port"), str),
    "SPIDERWEB_TELNET_USER": (("telnet", "telnet_user"), str),
    "SPIDERWEB_TELNET_PASSWORD": (("telnet", "telnet_password"), str),
}


def _values(environ):
    """{path: value} of the variables that are set (an empty variable counts as not set)."""
    values = {}
    for name, (path, convert) in VARIABLES.items():
        raw = environ.get(name)
        if raw is None or not raw.strip():
            continue
        try:
            values[path] = convert(raw)
        except ValueError:
            logger.error("%s ignored: %r is not valid", name, raw)
    return values


def locked_keys(environ=None):
    """The keys of the form fields (e.g. "mysql.host") that an environment variable sets."""
    return {".".join(path) for path in _values(os.environ if environ is None else environ)}


def apply(cfg, environ=None):
    """The configuration with the environment variables on top. The input is not changed.

    If the result is not valid the variables are ignored (and logged): the site must not start with a broken file."""
    values = _values(os.environ if environ is None else environ)
    if not values or not isinstance(cfg, dict):
        return cfg
    new = copy.deepcopy(cfg)
    for path, value in values.items():
        target = new
        for key in path[:-1]:
            if not isinstance(target.get(key), dict):
                target[key] = {}
            target = target[key]
        target[path[-1]] = value
    errors = validate_config(new)
    if errors:
        logger.error("Environment variables ignored, the configuration would not be valid: %s", "; ".join(errors))
        return cfg
    return new


def admin_password(environ=None):
    """The password of the administrator set by the environment, or None."""
    value = (os.environ if environ is None else environ).get(ADMIN_PASSWORD_VAR)
    return value if value else None


def differences(cfg, environ=None):
    """The keys ("mysql.host") that the environment sets and that `cfg` has with another value: they will not change."""
    result = []
    for path, value in _values(os.environ if environ is None else environ).items():
        current = cfg
        for key in path:
            current = current.get(key) if isinstance(current, dict) else None
        if str(current) != str(value):
            result.append(".".join(path))
    return result
