"""The configuration form: every parameter, poor and rich configurations, unknown keys, secrets and the menu."""
import copy
import json

import pytest
from werkzeug.datastructures import MultiDict

from lib import config_form
from lib.config_form import FIELDS, apply_form, check, menu_rows, sections
from lib.config_schema import MASK, validate_config
from tests.test_routes import GOOD_PASSWORD, app, client, login, make_user, services  # noqa: F401

MENU = [{"label": "Charts", "link": "/plots.html", "external": False},
        {"label": "Sources", "link": "https://github.com/coulisse/spiderweb/", "external": True}]

# what a config.json of the first versions has: nothing of the newer keys
POOR = {
    "mysql": {"host": "localhost", "user": "webdb", "passwd": "dbpass", "db": "dxcluster"},
    "timer": {"interval": 30000},
    "mycallsign": "IU1BOW",
    "mail": "foo@bar.com",
    "telnet": {"telnet_host": "dx.example", "telnet_port": "7300", "telnet_user": "IU1BOW", "telnet_password": ""},
    "menu": {"menu_list": MENU},
}

# every key of the form, with a value that is not the default, and keys that the form does not know
RICH = {
    "mysql": {"host": "db.example", "user": "webdb", "passwd": "dbpass", "db": "dx", "extra": "kept"},
    "timer": {"interval": 15000},
    "mycallsign": "IU1RICH",
    "mail": "rich@example.org",
    "session_hours": 24,
    "proxy_hops": 2,
    "registration_mode": "open",
    "spot_send_enabled": True,
    "spot_send_as_user": True,
    "websdr_enabled": False,
    "websdr_url": "https://sdr.example/?tune={freq}{mode}",
    "google_login": {"enabled": True, "client_id": "id.apps.googleusercontent.com", "client_secret": "gsecret",
                     "redirect_uri": "https://www.example.org/auth/google/callback", "extra": "kept"},
    "telnet": {"telnet_host": "cluster.example", "telnet_port": 7301, "telnet_user": "IU1RICH",
               "telnet_password": "tpass", "xx_telnet_host": "kept"},
    "menu": {"menu_list": copy.deepcopy(MENU)},
    "enable_cq_filter": "n",
    "_host": "kept",
}


def browser_form(cfg, **changes):
    """What the browser posts for the form of this configuration (the user changes the fields in `changes`)."""
    form = MultiDict()
    form.add("menu_present", "1")
    for section in sections(cfg):
        for item in section["fields"]:
            field, value = item["field"], item["value"]
            if field.key in changes:
                value = changes[field.key]
            if field.kind == "bool":
                form.add(field.name, "0")
                if value is True or value == "1":
                    form.add(field.name, "1")
            else:
                form.add(field.name, str(value))
    for number, row in enumerate(menu_rows(cfg)):
        form.add(f"menu-{number}-orig", str(row["orig"]))
        form.add(f"menu-{number}-label", row["label"])
        form.add(f"menu-{number}-link", row["link"])
        form.add(f"menu-{number}-external", "0")
        if row["external"]:
            form.add(f"menu-{number}-external", "1")
    return form


def flat(cfg, prefix=""):
    out = {}
    for key, value in cfg.items():
        if isinstance(value, dict):
            out.update(flat(value, prefix + key + "."))
        else:
            out[prefix + key] = json.dumps(value, sort_keys=True)
    return out


# values that the form accepts, for each field (not the ones of RICH/POOR)
GOOD = {
    "mycallsign": "IU1NEW", "mail": "new@example.org", "timer.interval": "45000", "websdr_enabled": "1",
    "websdr_url": "http://other.example/?tune={freq}{mode}", "session_hours": "48", "proxy_hops": "1",
    "registration_mode": "approval", "spot_send_enabled": "0", "spot_send_as_user": "1",
    "mysql.host": "newdb", "mysql.user": "newuser",
    "mysql.passwd": "new database password", "mysql.db": "newdb", "telnet.telnet_host": "new.cluster.example",
    "telnet.telnet_port": "7777", "telnet.telnet_user": "IU1NEW", "telnet.telnet_password": "new telnet password",
    "google_login.enabled": "0", "google_login.client_id": "new-id", "google_login.client_secret": "new secret",
    "google_login.redirect_uri": "https://new.example.org/auth/google/callback",
}
BAD = {
    "mycallsign": "", "mail": "", "timer.interval": "10", "websdr_url": "ftp://x", "session_hours": "0",
    "proxy_hops": "9", "registration_mode": "everybody", "mysql.host": "", "mysql.user": "", "mysql.db": "",
    "telnet.telnet_host": "", "telnet.telnet_port": "70000", "telnet.telnet_user": "",
    "google_login.redirect_uri": "http://evil.example/auth/google/callback",
}
NOT_NUMBERS = {"timer.interval": "abc", "session_hours": "1.5", "proxy_hops": "x", "telnet.telnet_port": "http"}


def test_the_form_knows_every_parameter_of_the_configuration():
    keys = {field.key for field in FIELDS}
    assert keys == set(GOOD)
    template = json.load(open("cfg/config.json.template"))
    for key in flat(template):
        assert key in keys or key.startswith("menu."), f"{key} of the template has no field in the form"


# --- every field changes only its own key ---

@pytest.mark.parametrize("field", FIELDS, ids=lambda f: f.key)
@pytest.mark.parametrize("base", ["rich", "poor"])
def test_each_field_changes_only_its_key(field, base):
    cfg = copy.deepcopy(RICH if base == "rich" else POOR)
    new, problems = apply_form(cfg, browser_form(cfg, **{field.key: GOOD[field.key]}))
    problems, others = check(new, problems)
    assert problems == {} and others == []
    before, after = flat(cfg), flat(new)
    changed = {key for key in set(before) | set(after) if before.get(key) != after.get(key)}
    expected = GOOD[field.key]
    if field.kind == "bool":
        expected = expected == "1"
    elif field.kind == "int":
        expected = int(expected)
    elif field.kind == "port":
        expected = int(expected) if isinstance(config_form._get(cfg, field.path), int) else expected
    value = config_form._get(new, field.path)
    if base == "poor" and not field.always and expected == field.default:
        assert value is None          # the value is the default of the program: the key is not added to the file
    else:
        assert value == expected
    assert changed <= {field.key}, f"{changed} changed with {field.key}"
    assert validate_config(new) == []


@pytest.mark.parametrize("field", [f for f in FIELDS if f.key in BAD], ids=lambda f: f.key)
def test_a_wrong_value_is_reported_on_its_field_and_nothing_is_saved(field):
    cfg = copy.deepcopy(RICH)
    new, problems = apply_form(cfg, browser_form(cfg, **{field.key: BAD[field.key]}))
    problems, others = check(new, problems)
    assert field.key in problems and problems[field.key]
    assert others == []


@pytest.mark.parametrize("key,value", NOT_NUMBERS.items())
def test_a_text_instead_of_a_number_is_refused(key, value):
    cfg = copy.deepcopy(RICH)
    new, problems = apply_form(cfg, browser_form(cfg, **{key: value}))
    assert key in problems
    assert config_form._get(new, tuple(key.split("."))) == config_form._get(cfg, tuple(key.split(".")))


def test_every_field_has_a_wrong_value_that_is_refused():
    refused = set(BAD) | set(NOT_NUMBERS) | {"websdr_enabled", "spot_send_enabled", "spot_send_as_user", "google_login.enabled",
                                             "mysql.passwd", "telnet.telnet_password", "google_login.client_id",
                                             "google_login.client_secret"}
    assert {f.key for f in FIELDS} == refused      # the others (switches, passwords) accept any value


def test_google_enabled_needs_the_client():
    cfg = copy.deepcopy(POOR)
    new, problems = apply_form(cfg, browser_form(cfg, **{"google_login.enabled": "1"}))
    problems, _ = check(new, problems)
    assert "google_login.client_id" in problems and "google_login.client_secret" in problems


# --- poor configurations ---

@pytest.mark.parametrize("cfg", [POOR, RICH], ids=["poor", "rich"])
def test_saving_the_form_without_changes_does_not_change_the_configuration(cfg):
    cfg = copy.deepcopy(cfg)
    new, problems = apply_form(cfg, browser_form(cfg))
    assert problems == {} and check(new, problems) == ({}, [])
    assert new == cfg


def test_a_poor_configuration_is_not_filled_with_defaults():
    cfg = copy.deepcopy(POOR)
    new, _ = apply_form(cfg, browser_form(cfg))
    for key in ("session_hours", "proxy_hops", "registration_mode", "spot_send_enabled", "spot_send_as_user", "websdr_enabled",
                "websdr_url", "google_login"):
        assert key not in new


def test_a_changed_optional_key_is_added_alone():
    cfg = copy.deepcopy(POOR)
    new, _ = apply_form(cfg, browser_form(cfg, **{"session_hours": "24", "google_login.client_id": "abc"}))
    assert new["session_hours"] == 24 and new["google_login"] == {"client_id": "abc"}
    assert set(flat(new)) - set(flat(POOR)) == {"session_hours", "google_login.client_id"}


def test_a_switch_set_to_its_default_is_not_written():
    cfg = copy.deepcopy(POOR)
    new, _ = apply_form(cfg, browser_form(cfg, **{"websdr_enabled": "1", "spot_send_enabled": "0"}))
    assert "websdr_enabled" not in new and "spot_send_enabled" not in new
    new, _ = apply_form(cfg, browser_form(cfg, **{"websdr_enabled": "0", "spot_send_enabled": "1"}))
    assert new["websdr_enabled"] is False and new["spot_send_enabled"] is True


def test_the_form_shows_the_defaults_for_the_missing_keys():
    values = {i["field"].key: i["value"] for s in sections(POOR) for i in s["fields"]}
    assert values["session_hours"] == 12 and values["proxy_hops"] == 0 and values["registration_mode"] == "off"
    assert values["websdr_enabled"] is True and values["spot_send_enabled"] is False
    assert values["google_login.enabled"] is False and values["websdr_url"] == ""
    present = {i["field"].key: i["present"] for s in sections(POOR) for i in s["fields"]}
    assert present["session_hours"] is False and present["mycallsign"] is True


def test_the_old_registration_key_is_read_as_approval_and_left_alone():
    cfg = copy.deepcopy(POOR)
    cfg["registration_enabled"] = True
    values = {i["field"].key: i["value"] for s in sections(cfg) for i in s["fields"]}
    assert values["registration_mode"] == "approval"
    new, _ = apply_form(cfg, browser_form(cfg))
    assert new == cfg                                              # nothing added
    new, _ = apply_form(cfg, browser_form(cfg, registration_mode="off"))
    assert new["registration_mode"] == "off" and new["registration_enabled"] is True


def test_the_unknown_keys_are_kept():
    cfg = copy.deepcopy(RICH)
    new, _ = apply_form(cfg, browser_form(cfg, **GOOD))
    assert new["enable_cq_filter"] == "n" and new["_host"] == "kept"
    assert new["telnet"]["xx_telnet_host"] == "kept"
    assert new["mysql"]["extra"] == "kept" and new["google_login"]["extra"] == "kept"


def test_a_form_with_only_some_fields_leaves_the_others_alone():
    cfg = copy.deepcopy(RICH)
    new, problems = apply_form(cfg, MultiDict({"f__mycallsign": "IU1ONE"}))
    assert problems == {} and new["mycallsign"] == "IU1ONE"
    assert {k: v for k, v in flat(new).items() if k != "mycallsign"} == {k: v for k, v in flat(cfg).items() if k != "mycallsign"}


def test_the_form_works_on_an_empty_configuration():
    new, problems = apply_form({}, MultiDict({"f__mycallsign": "IU1ONE"}))
    assert new == {"mycallsign": "IU1ONE"} and problems == {}
    assert sections({})[0]["fields"][0]["value"] == ""                # nothing breaks showing it


# --- types ---

def test_the_type_of_the_port_is_the_one_of_the_file():
    text, number = copy.deepcopy(POOR), copy.deepcopy(POOR)
    number["telnet"]["telnet_port"] = 7300
    assert apply_form(text, browser_form(text, **{"telnet.telnet_port": "7777"}))[0]["telnet"]["telnet_port"] == "7777"
    assert apply_form(number, browser_form(number, **{"telnet.telnet_port": "7777"}))[0]["telnet"]["telnet_port"] == 7777


def test_numbers_are_saved_as_numbers():
    new, _ = apply_form(copy.deepcopy(POOR), browser_form(POOR, **{"timer.interval": "45000", "session_hours": "6", "proxy_hops": "3"}))
    assert new["timer"]["interval"] == 45000 and new["session_hours"] == 6 and new["proxy_hops"] == 3


# --- secrets ---

@pytest.mark.parametrize("key", ["mysql.passwd", "telnet.telnet_password", "google_login.client_secret"])
def test_a_secret_is_never_shown_and_the_mask_keeps_it(key):
    cfg = copy.deepcopy(RICH)
    secret = config_form._get(cfg, tuple(key.split(".")))
    shown = [i["value"] for s in sections(cfg) for i in s["fields"] if i["field"].key == key]
    assert shown == [MASK] and secret not in shown
    new, _ = apply_form(cfg, browser_form(cfg))
    assert config_form._get(new, tuple(key.split("."))) == secret


@pytest.mark.parametrize("key", ["mysql.passwd", "telnet.telnet_password", "google_login.client_secret"])
def test_a_new_secret_replaces_the_stored_one_and_an_empty_one_clears_it(key):
    cfg = copy.deepcopy(RICH)
    path = tuple(key.split("."))
    new, _ = apply_form(cfg, browser_form(cfg, **{key: " with spaces "}))
    assert config_form._get(new, path) == " with spaces "
    new, _ = apply_form(cfg, browser_form(cfg, **{key: ""}))
    assert config_form._get(new, path) == ""


def test_a_missing_password_is_written_because_the_program_needs_it():
    cfg = copy.deepcopy(POOR)
    del cfg["telnet"]["telnet_password"]
    new, _ = apply_form(cfg, browser_form(cfg))
    assert new["telnet"]["telnet_password"] == ""


# --- the menu ---

def test_the_menu_can_be_edited_added_removed_and_reordered():
    cfg = copy.deepcopy(RICH)
    form = browser_form(cfg)
    form.setlist("menu-0-label", ["Charts and stats"])
    form.setlist("menu-1-external", ["0"])
    for key, value in {"menu-2-orig": "", "menu-2-label": "Chat", "menu-2-link": "https://chat.example/", "menu-2-external": "1"}.items():
        form.add(key, value)
    new, problems = apply_form(cfg, form)
    assert check(new, problems) == ({}, [])
    assert [e["label"] for e in new["menu"]["menu_list"]] == ["Charts and stats", "Sources", "Chat"]
    assert new["menu"]["menu_list"][1]["external"] is False and new["menu"]["menu_list"][2]["external"] is True
    # reordered and one removed: the position says the order, not the number of the row
    form = MultiDict([("menu_present", "1"),
                      ("menu-5-label", "Second"), ("menu-5-link", "/b"), ("menu-5-orig", "1"), ("menu-5-external", "0"),
                      ("menu-2-label", "First"), ("menu-2-link", "/a"), ("menu-2-orig", "0"), ("menu-2-external", "0")])
    new, _ = apply_form(cfg, form)
    assert [e["label"] for e in new["menu"]["menu_list"]] == ["First", "Second"]


def test_the_unknown_keys_of_a_kept_menu_item_are_preserved():
    cfg = copy.deepcopy(POOR)
    cfg["menu"]["menu_list"][0]["icon"] = "bi-graph"
    form = browser_form(cfg)
    form.setlist("menu-0-label", ["Renamed"])
    new, _ = apply_form(cfg, form)
    assert new["menu"]["menu_list"][0] == {"label": "Renamed", "link": "/plots.html", "external": False, "icon": "bi-graph"}


def test_an_empty_row_is_ignored_and_a_wrong_link_is_reported_on_its_row():
    cfg = copy.deepcopy(POOR)
    form = browser_form(cfg)
    form.add("menu-2-orig", "")
    form.add("menu-2-label", "")
    form.add("menu-2-link", "")
    form.add("menu-3-label", "Bad")
    form.add("menu-3-link", "javascript:alert(1)")
    new, problems = apply_form(cfg, form)
    problems, others = check(new, problems)
    assert list(problems) == ["menu.3"] and "link" in problems["menu.3"] and others == []


def test_all_the_items_can_be_removed_and_too_many_are_refused():
    cfg = copy.deepcopy(POOR)
    new, _ = apply_form(cfg, MultiDict({"menu_present": "1"}))
    assert new["menu"]["menu_list"] == []
    form = MultiDict({"menu_present": "1"})
    for number in range(config_form.MAX_MENU_ROWS + 1):
        form.add(f"menu-{number}-label", f"Item {number}")
        form.add(f"menu-{number}-link", "/x")
    assert "menu" in apply_form(cfg, form)[1]


def test_without_the_menu_in_the_form_the_menu_is_left_alone():
    cfg = copy.deepcopy(POOR)
    assert apply_form(cfg, MultiDict({"f__mycallsign": "IU1ONE"}))[0]["menu"] == cfg["menu"]


# --- the page ---

def admin(client, services):
    make_user(services, "iu1adm", "admin")
    login(client, "iu1adm")


def test_the_page_has_an_input_for_every_parameter_with_the_stored_value(client, services):
    services["config"].cfg = copy.deepcopy(RICH)
    admin(client, services)
    page = client.get("/admin").get_data(as_text=True)
    for field in FIELDS:
        assert f'name="{field.name}"' in page, field.key
    for text in ("IU1RICH", "rich@example.org", "db.example", "cluster.example", "7301", "15000",
                 "id.apps.googleusercontent.com", "https://sdr.example/?tune={freq}{mode}"):
        assert text in page
    for secret in ("dbpass", "tpass", "gsecret"):
        assert secret not in page
    assert page.count(MASK) >= 3 and 'name="menu-1-label" value="Sources"' in page
    assert "Opens in a new tab" in page and "New tab</label>" not in page
    assert "Advanced (JSON)" in page and 'name="configurations_data"' in page      # the JSON editor is still there


def test_posting_the_form_changes_the_configuration(client, services):
    services["config"].cfg = copy.deepcopy(POOR)
    admin(client, services)
    form = browser_form(POOR, **{"mycallsign": "IU1NEW", "session_hours": "6", "google_login.client_id": "abc"})
    response = client.post("/admin/update_config_form", data=form)
    assert response.status_code == 302
    saved = services["config"].saved
    assert saved["mycallsign"] == "IU1NEW" and saved["session_hours"] == 6 and saved["google_login"] == {"client_id": "abc"}
    assert saved["mysql"]["passwd"] == "dbpass" and "proxy_hops" not in saved           # secret kept, nothing else added
    assert services["data_manager"].reinitialised is True


def test_the_administrator_can_ask_if_the_data_are_still_being_updated(client, services):
    admin(client, services)
    assert client.get("/admin/reload_status").get_json() == {"busy": False, "error": None}
    services["data_manager"].reloading = True
    assert client.get("/admin/reload_status").get_json()["busy"] is True
    assert b'id="reload-banner"' in client.get("/admin").data


def test_the_status_of_the_reload_is_for_the_administrator_only(client, services):
    assert client.get("/admin/reload_status").status_code in (302, 401)


def test_a_wrong_form_is_not_saved_and_is_shown_again_with_the_errors(client, services):
    services["config"].cfg = copy.deepcopy(RICH)
    admin(client, services)
    form = browser_form(RICH, **{"mycallsign": "IU1KEEP", "timer.interval": "5", "mysql.host": ""})
    response = client.post("/admin/update_config_form", data=form)
    page = response.get_data(as_text=True)
    assert response.status_code == 400 and services["config"].saved is None
    assert services["config"].cfg["mycallsign"] == "IU1RICH"
    assert 'value="IU1KEEP"' in page                                   # what the user wrote is still there
    assert page.count("is-invalid") >= 2 and "between 1000 and 3600000" in page and "must not be empty" in page
    assert "dbpass" not in page and "tpass" not in page


def test_a_wrong_menu_is_shown_again_with_its_error(client, services):
    services["config"].cfg = copy.deepcopy(POOR)
    admin(client, services)
    form = browser_form(POOR)
    form.setlist("menu-1-link", ["javascript:alert(1)"])
    response = client.post("/admin/update_config_form", data=form)
    page = response.get_data(as_text=True)
    assert response.status_code == 400 and services["config"].saved is None
    assert 'value="javascript:alert(1)"' in page and "a path starting with /" in page


def test_the_form_is_for_administrators_only(client, services):
    make_user(services, "iu1bow")
    login(client, "iu1bow")
    client.post("/admin/update_config_form", data=browser_form(POOR, mycallsign="HACKED"))
    assert services["config"].saved is None


def test_the_json_editor_still_saves(client, services):
    services["config"].cfg = copy.deepcopy(RICH)
    admin(client, services)
    edited = copy.deepcopy(RICH)
    edited["mysql"]["passwd"] = MASK
    edited["mycallsign"] = "FROMJSON"
    client.post("/admin/update_config", data={"configurations_data": json.dumps(edited)})
    assert services["config"].saved["mycallsign"] == "FROMJSON" and services["config"].saved["mysql"]["passwd"] == "dbpass"


def test_the_form_writes_the_real_file_without_touching_the_other_keys(tmp_path, monkeypatch):
    import logging
    import lib.appconfig as appconfig
    path = tmp_path / "config.json"
    path.write_text(json.dumps(POOR))
    monkeypatch.setattr(appconfig.CONST, "CFG_JSON", str(path))
    monkeypatch.setattr(appconfig.AppConfig, "BACKUP", str(path) + ".bak")
    config = appconfig.AppConfig(logging.getLogger("test"))
    new, problems = apply_form(config.cfg, browser_form(config.cfg, **{"session_hours": "8", "registration_mode": "open"}))
    assert check(new, problems) == ({}, []) and config.save_config(new)
    on_disk = json.loads(path.read_text())
    assert on_disk == {**POOR, "session_hours": 8, "registration_mode": "open"}
    assert json.loads((tmp_path / "config.json.bak").read_text()) == POOR
