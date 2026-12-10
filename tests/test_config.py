import copy
import json
import logging

import pytest

import lib.constants as CONST
from lib import appconfig
from lib.appconfig import AppConfig
from lib.config_schema import MASK, mask_secrets, restore_secrets, validate_config

with open("cfg/config.json.template") as f:
    TEMPLATE = json.load(f)


def changed(**path_values):
    cfg = copy.deepcopy(TEMPLATE)
    for path, value in path_values.items():
        node = cfg
        *parents, last = path.split("__")
        for p in parents:
            node = node[p]
        node[last] = value
    return cfg


def test_the_template_is_valid():
    assert validate_config(TEMPLATE) == []


@pytest.mark.parametrize("cfg", [
    changed(timer__interval=10),
    changed(timer__interval="30000"),
    changed(timer__interval=True),
    changed(mycallsign=""),
    changed(mycallsign="X" * 21),
    changed(telnet__telnet_port="0"),
    changed(telnet__telnet_port="abc"),
    changed(telnet__telnet_port=70000),
    changed(registration_enabled="true"),
    changed(websdr_url="javascript:alert(1)"),
    changed(mysql__host=""),
    changed(menu__menu_list="x"),
    changed(menu__menu_list=[{"label": "a", "link": "javascript:alert(1)"}]),
    changed(menu__menu_list=[{"label": "a", "link": "//evil.example"}]),
    changed(menu__menu_list=[{"label": "", "link": "/x"}]),
    [], "text", None,
])
def test_invalid_configurations_are_refused(cfg):
    assert validate_config(cfg)


def test_missing_sections_are_reported():
    assert any("telnet" in e for e in validate_config({"mysql": TEMPLATE["mysql"]}))


def test_valid_variations():
    assert validate_config(changed(telnet__telnet_port=7300)) == []
    assert validate_config(changed(menu__menu_list=[{"label": "a", "link": "https://x.org"}])) == []
    assert validate_config(changed(websdr_url="")) == []


def test_secrets_are_masked_and_restored():
    cfg = changed(mysql__passwd="s3cret", telnet__telnet_password="t0p")
    masked = mask_secrets(cfg)
    assert masked["mysql"]["passwd"] == MASK and masked["telnet"]["telnet_password"] == MASK
    assert cfg["mysql"]["passwd"] == "s3cret"  # the original is untouched
    assert restore_secrets(copy.deepcopy(masked), cfg) == cfg
    edited = copy.deepcopy(masked)
    edited["mysql"]["passwd"] = "new"
    assert restore_secrets(edited, cfg)["mysql"]["passwd"] == "new"
    assert mask_secrets(TEMPLATE)["telnet"]["telnet_password"] == ""  # nothing to hide


@pytest.fixture
def cfg_dir(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    monkeypatch.setattr(CONST, "CFG_JSON", str(path))
    monkeypatch.setattr(AppConfig, "BACKUP", str(path) + ".bak")
    return path


def test_save_keeps_a_backup_and_refuses_invalid_data(cfg_dir):
    manager = AppConfig(logging.getLogger("t"))  # no file: the template
    first = changed(mycallsign="IU1AAA")
    assert manager.save_config(first) and json.loads(cfg_dir.read_text())["mycallsign"] == "IU1AAA"
    second = changed(mycallsign="IU1BBB")
    assert manager.save_config(second)
    assert json.loads(open(AppConfig.BACKUP).read())["mycallsign"] == "IU1AAA"
    assert not manager.save_config(changed(timer__interval=1))
    assert json.loads(cfg_dir.read_text())["mycallsign"] == "IU1BBB"
    assert manager.cfg["mycallsign"] == "IU1BBB"
    assert (cfg_dir.stat().st_mode & 0o777) == 0o600


def test_a_broken_file_falls_back_to_the_backup(cfg_dir):
    manager = AppConfig(logging.getLogger("t"))
    manager.save_config(changed(mycallsign="IU1AAA"))
    manager.save_config(changed(mycallsign="IU1BBB"))
    cfg_dir.write_text("{ not json")
    assert AppConfig(logging.getLogger("t")).cfg["mycallsign"] == "IU1AAA"
    cfg_dir.write_text(json.dumps(changed(timer__interval=5)))
    assert AppConfig(logging.getLogger("t")).cfg["mycallsign"] == "IU1AAA"


@pytest.mark.parametrize("url", [5, True, ["http://a"], {"a": 1}])
def test_websdr_url_that_is_not_a_text_is_reported_not_an_error(url):
    assert any(e.startswith("websdr_url") for e in validate_config(changed(websdr_url=url)))
