import copy
import json
import logging
from unittest.mock import Mock

import pytest

import lib.constants as CONST
from lib import env_config, user_manager as user_manager_module
from lib.appconfig import AppConfig
from lib.user_manager import UserManager

with open("cfg/config.json.template") as f:
    TEMPLATE = json.load(f)
STRONG = "a-long-and-unusual-passphrase-42"


def test_variables_are_applied_on_top_of_the_configuration():
    environ = {"SPIDERWEB_DB_HOSTNAME": "cluster-db", "SPIDERWEB_INTERVALL": "45000",
               "SPIDERWEB_TELNET_PORT": "7301", "SPIDERWEB_CLUSTER_CALLSIGN": "IU1BOW-1"}
    original = copy.deepcopy(TEMPLATE)
    cfg = env_config.apply(TEMPLATE, environ)
    assert cfg["mysql"]["host"] == "cluster-db" and cfg["timer"]["interval"] == 45000
    assert cfg["telnet"]["telnet_port"] == "7301" and cfg["mycallsign"] == "IU1BOW-1"
    assert cfg["mysql"]["user"] == TEMPLATE["mysql"]["user"]     # what is not set stays
    assert TEMPLATE == original                                  # the input is not changed
    assert env_config.locked_keys(environ) == {"mysql.host", "timer.interval", "telnet.telnet_port", "mycallsign"}


def test_empty_variables_do_nothing():
    assert env_config.apply(TEMPLATE, {"SPIDERWEB_DB_NAME": "  "}) == TEMPLATE
    assert env_config.locked_keys({"SPIDERWEB_DB_NAME": ""}) == set()


@pytest.mark.parametrize("environ", [{"SPIDERWEB_INTERVAL": "soon"}, {"SPIDERWEB_INTERVAL": "5"},
                                     {"SPIDERWEB_TELNET_PORT": "99999"}])
def test_a_value_that_is_not_valid_is_ignored(environ):
    assert env_config.apply(TEMPLATE, environ) == TEMPLATE


@pytest.fixture
def cfg_dir(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    monkeypatch.setattr(CONST, "CFG_JSON", str(path))
    monkeypatch.setattr(CONST, "CFG_JSON_TEMPLATE", "cfg/config.json.template")
    monkeypatch.setattr(AppConfig, "BACKUP", str(path) + ".bak")
    return path


def test_the_environment_wins_and_is_saved_in_the_file(cfg_dir, monkeypatch):
    monkeypatch.setenv("SPIDERWEB_DB_HOSTNAME", "cluster-db")
    manager = AppConfig(logging.getLogger("t"))
    assert manager.cfg["mysql"]["host"] == "cluster-db"
    assert json.loads(cfg_dir.read_text())["mysql"]["host"] == "cluster-db"
    # a save from the administration page cannot change what the environment sets
    edited = copy.deepcopy(manager.cfg)
    edited["mysql"]["host"] = "other"
    edited["mycallsign"] = "IU1XYZ"
    assert manager.save_config(edited)
    saved = json.loads(cfg_dir.read_text())
    assert saved["mysql"]["host"] == "cluster-db" and saved["mycallsign"] == "IU1XYZ"
    # removing the variable keeps the value in the file, and the page can change it again
    monkeypatch.delenv("SPIDERWEB_DB_HOSTNAME")
    manager = AppConfig(logging.getLogger("t"))
    assert manager.cfg["mysql"]["host"] == "cluster-db"
    edited = copy.deepcopy(manager.cfg)
    edited["mysql"]["host"] = "other"
    assert manager.save_config(edited) and manager.cfg["mysql"]["host"] == "other"


def test_without_variables_nothing_is_written(cfg_dir):
    AppConfig(logging.getLogger("t"))
    assert not cfg_dir.exists()


def test_locked_fields_are_read_only_in_the_form():
    from lib import config_form
    sections = config_form.sections(TEMPLATE, locked={"mysql.host"})
    fields = {item["field"].key: item for section in sections for item in section["fields"]}
    assert fields["mysql.host"]["locked"] and not fields["mysql.user"]["locked"]


@pytest.fixture
def users(tmp_path, monkeypatch):
    monkeypatch.setattr(user_manager_module, "USER_DB_FILE", str(tmp_path / "users.db"))
    return UserManager()


def test_admin_password_from_the_environment(users, monkeypatch):
    users.ensure_admin("admin", "password")
    assert users.get_user_by_username("admin").must_change_password
    monkeypatch.setenv("SPIDERWEB_ADMINPASSWORD", STRONG)
    users.apply_admin_password_from_environment("admin")
    admin = users.get_user_by_username("admin")
    assert admin.profile == "admin" and not admin.must_change_password
    assert users.verify_user("admin", STRONG)
    hash_before = admin.password_hash
    users.apply_admin_password_from_environment("admin")      # same password: not stored again
    assert users.get_user_by_username("admin").password_hash == hash_before
    monkeypatch.setenv("SPIDERWEB_ADMINPASSWORD", STRONG + "-new")   # changed variable: changed password
    users.apply_admin_password_from_environment("admin")
    assert users.verify_user("admin", STRONG + "-new") and not users.verify_user("admin", STRONG)


def test_a_weak_admin_password_from_the_environment_is_ignored(users, monkeypatch):
    users.ensure_admin("admin", "password")
    monkeypatch.setenv("SPIDERWEB_ADMINPASSWORD", "short")
    users.apply_admin_password_from_environment("admin")
    assert users.verify_user("admin", "password")



def test_differences_lists_what_the_environment_will_not_let_change():
    cfg = copy.deepcopy(TEMPLATE)
    cfg["mysql"]["host"] = "other"
    environ = {"SPIDERWEB_DB_HOSTNAME": "cluster-db", "SPIDERWEB_DB_NAME": cfg["mysql"]["db"]}
    assert env_config.differences(cfg, environ) == ["mysql.host"]


def test_the_log_of_a_refused_admin_password_does_not_contain_it(users, monkeypatch):
    monkeypatch.setenv("SPIDERWEB_ADMINPASSWORD", "short-secret")
    log = Mock()
    users.apply_admin_password_from_environment("admin", log=log)
    log.error.assert_called_once()
    assert "SPIDERWEB_ADMINPASSWORD ignored" in str(log.error.call_args)
    assert "short-secret" not in str(log.mock_calls)
