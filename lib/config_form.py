"""The configuration as a form (administration page): which fields there are, how a form becomes a config.json.

The form works on the configuration that is already stored: only the keys that the form knows are changed, the other
keys of the file stay as they are, and an optional key that is missing is not added unless the user changes it.
So a poor config.json (without the keys of the newer versions) can be edited, and is not filled with defaults.
The values are checked by lib/config_schema.validate_config, the same check of the JSON editor.
"""
import copy
import re
from dataclasses import dataclass

from lib.config_schema import MASK, validate_config
from lib.settings import REGISTRATION_MODES, registration_mode


@dataclass(frozen=True)
class Field:
    path: tuple
    kind: str                 # text, url, int, port, bool, select, secret
    label: str
    help: str = ""
    default: object = ""      # what the program uses when the key is missing
    always: bool = False      # the program needs the key: it is written even if it has the default value
    choices: tuple = ()
    minimum: int = None
    maximum: int = None
    maxlength: int = 100
    section: str = ""

    @property
    def key(self):
        return ".".join(self.path)

    @property
    def name(self):
        return "f__" + "__".join(self.path)


SITE, ACCESS, DATABASE, TELNET, GOOGLE = "Site", "Access and sessions", "Database (MariaDB)", "DX cluster (telnet)", "Login with Google"

FIELDS = (
    Field(("mycallsign",), "text", "Callsign of the site", "Shown in the page titles and in the menu bar.", always=True, maxlength=20, section=SITE),
    Field(("mail",), "text", "Contact email", "Shown in the footer for who wants to connect a cluster.", always=True, maxlength=100, section=SITE),
    Field(("timer", "interval"), "int", "Update of the spot list (ms)", "Milliseconds between two updates of the page. From 1000.", 30000, True, minimum=1000, maximum=3_600_000, section=SITE),
    Field(("websdr_enabled",), "bool", "Headphones icon (WebSDR)", "Show the icon that opens a WebSDR receiver tuned on the spot.", True, section=SITE),
    Field(("websdr_url",), "url", "WebSDR address", "With {freq} and {mode}. Empty: no icon.", "", maxlength=500, section=SITE),

    Field(("session_hours",), "int", "Login duration (hours)", "After this time the login is asked again. From 1 to 720.", 12, minimum=1, maximum=720, section=ACCESS),
    Field(("proxy_hops",), "int", "Reverse proxies in front of the site", "0 without proxy; 1 behind nginx or Cloudflare. Needs a restart.", 0, minimum=0, maximum=5, section=ACCESS),
    Field(("registration_mode",), "select", "Registration of new users", "off: closed. approval: an administrator approves each request. open: active at once.", "off", choices=REGISTRATION_MODES, section=ACCESS),
    Field(("spot_send_enabled",), "bool", "Users can send spots", "Logged-in users whose username is their callsign can send spots to the cluster.", False, section=ACCESS),
    Field(("spot_send_as_user",), "bool", "Spots with the callsign of the user", "The spot is sent with a login of the user on the cluster, so the spotter is the user. Off: all the spots are sent with the login of the site. The callsigns of the users are not checked: use it with the registration approved by an administrator.", False, section=ACCESS),

    Field(("mysql", "host"), "text", "Host", "The server of the DXSpider database.", always=True, maxlength=255, section=DATABASE),
    Field(("mysql", "user"), "text", "User", always=True, section=DATABASE),
    Field(("mysql", "passwd"), "secret", "Password", "Hidden. Leave it as it is to keep it.", always=True, section=DATABASE),
    Field(("mysql", "db"), "text", "Database", always=True, section=DATABASE),

    Field(("telnet", "telnet_host"), "text", "Host", "The cluster that the site connects to.", always=True, maxlength=255, section=TELNET),
    Field(("telnet", "telnet_port"), "port", "Port", "From 1 to 65535.", "7300", True, minimum=1, maximum=65535, section=TELNET),
    Field(("telnet", "telnet_user"), "text", "User", "The callsign used by the site (it signs in and sends the spots).", always=True, section=TELNET),
    Field(("telnet", "telnet_password"), "secret", "Password", "Hidden. Empty if the cluster does not ask one.", always=True, section=TELNET),

    Field(("google_login", "enabled"), "bool", "Enable the login with Google", "Needs https (or localhost) and the client below. See docs/google-login.md.", False, section=GOOGLE),
    Field(("google_login", "client_id"), "text", "Client ID", maxlength=300, section=GOOGLE),
    Field(("google_login", "client_secret"), "secret", "Client secret", "Hidden. Leave it as it is to keep it.", maxlength=300, section=GOOGLE),
    Field(("google_login", "redirect_uri"), "url", "Return address (optional)", "Only if a proxy changes the address of the site. It ends with /auth/google/callback.", maxlength=300, section=GOOGLE),
)
SECTIONS = (SITE, ACCESS, DATABASE, TELNET, GOOGLE)
MAX_MENU_ROWS = 30
MENU_NAME = re.compile(r"^menu-(\d+)-(label|link|external|orig)$")


def _get(cfg, path, default=None):
    for key in path:
        if not isinstance(cfg, dict) or key not in cfg:
            return default
        cfg = cfg[key]
    return cfg


def _present(cfg, path):
    marker = object()
    return _get(cfg, path, marker) is not marker


def _set(cfg, path, value):
    for key in path[:-1]:
        if not isinstance(cfg.get(key), dict):
            cfg[key] = {}
        cfg = cfg[key]
    cfg[path[-1]] = value


def _same(a, b):
    return str(a) == str(b) if isinstance(a, (int, str)) and isinstance(b, (int, str)) and not isinstance(a, bool) \
        and not isinstance(b, bool) else a == b


def _effective(field, cfg):
    """What the program uses for this field: the stored value, or the default (the old key of the registration counts)."""
    if field.path == ("registration_mode",):
        return registration_mode(cfg)
    current = _get(cfg, field.path)
    return field.default if current is None else current


def _posted(form, field):
    """The text posted for a field, or None if the form does not have it (the field is then left alone)."""
    values = form.getlist(field.name) if hasattr(form, "getlist") else ([form[field.name]] if field.name in form else [])
    if not values:
        return None
    return values[-1]      # a checkbox has a hidden 0 before it


def _parse(field, raw, current):
    """The value of a posted text, or ValueError with what the user has to fix."""
    if field.kind == "bool":
        return raw == "1"
    text = raw.strip()
    if field.kind == "int":
        try:
            return int(text)
        except ValueError:
            raise ValueError("must be a whole number")
    if field.kind == "port":
        if not text.isdigit():
            raise ValueError("must be a number between 1 and 65535")
        return int(text) if isinstance(current, int) and not isinstance(current, bool) else text
    if field.kind == "select":
        if text not in field.choices:
            raise ValueError("choose one of: " + ", ".join(field.choices))
        return text
    if field.kind == "secret":
        return raw          # spaces can be part of a password
    return text


def _menu_posted(form):
    """{position: {label, link, external, orig}} of the rows posted; a checkbox has a hidden 0 before it."""
    rows = {}
    for key in form:
        found = MENU_NAME.match(key)
        if found:
            values = form.getlist(key) if hasattr(form, "getlist") else [form[key]]
            rows.setdefault(int(found.group(1)), {})[found.group(2)] = values[-1]
    return rows


def _menu_from_form(form, current):
    """The menu posted, or None if the form has not the menu. Unknown keys of an entry that is kept are preserved."""
    if "menu_present" not in form:
        return None
    rows = _menu_posted(form)
    menu = []
    for number in sorted(rows):
        row = rows[number]
        label, link = (row.get("label") or "").strip(), (row.get("link") or "").strip()
        if not label and not link:
            continue                      # an empty row that the user has not filled
        entry = {}
        origin = row.get("orig", "")
        if origin.isdigit() and int(origin) < len(current):
            entry = copy.deepcopy(current[int(origin)]) if isinstance(current[int(origin)], dict) else {}
        entry.update({"label": label, "link": link, "external": row.get("external") == "1"})
        menu.append(entry)
    return menu


def apply_form(cfg, form):
    """(new configuration, {field key: problem}) from a posted form. The new configuration is not saved here."""
    new = copy.deepcopy(cfg) if isinstance(cfg, dict) else {}
    problems = {}
    for field in FIELDS:
        raw = _posted(form, field)
        if raw is None:
            continue
        current = _get(new, field.path)
        if field.kind == "secret" and raw == MASK:
            continue                      # the mask means: keep the stored one
        try:
            value = _parse(field, raw, current)
        except ValueError as error:
            problems[field.key] = str(error)
            continue
        effective = _effective(field, new)
        if not _present(new, field.path):
            if field.always or not _same(value, effective):
                _set(new, field.path, value)
        elif not _same(value, current):
            _set(new, field.path, value)
    entries = _get(new, ("menu", "menu_list"), [])
    menu = _menu_from_form(form, entries if isinstance(entries, list) else [])
    if menu is not None and len(menu) > MAX_MENU_ROWS:
        problems["menu"] = f"at most {MAX_MENU_ROWS} items"
    elif menu is not None and menu != entries:
        _set(new, ("menu", "menu_list"), menu)
    return new, problems


def _problem_key(message):
    """('telnet.telnet_port', 'a port between...') from a message of validate_config."""
    where, _, text = message.partition(": ")
    return where, text or message


def check(cfg, problems):
    """Adds the problems of validate_config to the ones of the form: ({key: text}, [text of what has no field])."""
    problems = dict(problems)
    others = []
    known = {field.key for field in FIELDS}
    for message in validate_config(cfg):
        where, text = _problem_key(message)
        row = re.match(r"menu\.menu_list\[(\d+)\]", where)
        if where in known:
            problems.setdefault(where, text)
        elif row:
            problems.setdefault("menu." + row.group(1), message.split(": ", 1)[-1] + f" ({where.split('.')[-1]})")
        else:
            others.append(message)
    return problems, others


def menu_rows(cfg):
    entries = _get(cfg, ("menu", "menu_list"), [])
    rows = []
    for number, entry in enumerate(entries if isinstance(entries, list) else []):
        entry = entry if isinstance(entry, dict) else {}
        rows.append({"label": entry.get("label", ""), "link": entry.get("link", ""),
                     "external": entry.get("external") is True, "orig": number})
    return rows


def posted_menu_rows(form):
    """The menu rows as the user has posted them (to show them again with the errors)."""
    rows = _menu_posted(form)
    return [{"label": r.get("label", ""), "link": r.get("link", ""), "external": r.get("external") == "1",
             "orig": r.get("orig", "")} for _, r in sorted(rows.items())
            if (r.get("label") or "").strip() or (r.get("link") or "").strip()]


def sections(cfg, form=None, problems=None, locked=()):
    """What the template shows: the fields of each section with their value (stored, or posted) and problem."""
    problems = problems or {}
    result = []
    for title in SECTIONS:
        fields = []
        for field in (f for f in FIELDS if f.section == title):
            stored = _get(cfg, field.path)
            posted = _posted(form, field) if form is not None else None
            if field.kind == "secret":
                value = MASK if (stored or (posted == MASK)) else ""
            elif posted is not None:
                value = (posted == "1") if field.kind == "bool" else posted
            else:
                value = _effective(field, cfg)
            fields.append({"field": field, "name": field.name, "value": value, "problem": problems.get(field.key),
                           "present": _present(cfg, field.path), "locked": field.key in locked})
        result.append({"title": title, "fields": fields})
    return result
