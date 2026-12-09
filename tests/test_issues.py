"""Tests for the open issues of the project: #40, #48, #61, #96."""
import json
import logging

import pytest

from lib.datamanager import DataManager
from lib.qry_builder import query_build, query_build_callsign
from lib.spotmode import exclusive_modes

LOGGER = logging.getLogger("test")
MODES = json.load(open("cfg/modes.json"))
BANDS = json.load(open("cfg/bands.json"))
CONTINENTS = json.load(open("cfg/continents.json"))


def build(adxo_calls=(), **parameters):
    parameters.setdefault("lr", 0)
    return query_build(LOGGER, parameters, BANDS, MODES, CONTINENTS, adxo_calls)


def _overlap(a, b):
    return a["min"] <= b["max"] and b["min"] <= a["max"]


def test_issue_40_cw_and_phone_filters_exclude_the_digital_segments():
    modes = {m["id"]: m["freq"] for m in exclusive_modes(MODES)["modes"]}
    digital = modes["digi"] + modes["digi-ft8"] + modes["digi-ft4"]
    for mode_id in ("cw", "phone"):
        assert modes[mode_id], mode_id
        assert not [(c, d) for c in modes[mode_id] for d in digital if _overlap(c, d)], mode_id
    # the part of CW outside the digital segments is still there
    assert any(r["min"] <= 14025 <= r["max"] for r in modes["cw"])
    assert not any(r["min"] <= 14074.5 <= r["max"] for r in modes["cw"])
    assert not any(r["min"] <= 50313.5 <= r["max"] for r in modes["cw"])


def test_issue_48_wildcards_in_the_callsign_filter():
    query, params = build(dxcalls=["IU1BOW", "OE5*", "K1?"])
    assert "spotcall IN (?)" in query and query.count("spotcall LIKE ?") == 2
    assert list(params[1:]) == ["IU1BOW", "OE5%", "K1_"]
    assert query.count("?") == len(params)


def test_issue_48_wildcards_cannot_inject_sql_or_like_characters():
    assert build(dxcalls=["A%B*"])[0] == ""
    assert build(dxcalls=["X' OR '1'='1*"])[0] == ""


def test_issue_48_wildcards_in_the_callsign_search():
    query, params = query_build_callsign(LOGGER, "OE5*")
    assert query.count("LIKE ?") == 2 and params == ("OE5%", "OE5%")
    assert "LIKE" not in query_build_callsign(LOGGER, "OE5AAA")[0]


def test_issue_61_only_announced_dx_operations():
    query, params = build(adxo_calls=["J75K", "bad callsign that is too long", "VK9XX"], adxo=True)
    assert "spotcall IN (?,?)" in query and list(params[1:]) == ["J75K", "VK9XX"]
    assert "1 = 0" in build(adxo_calls=[], adxo=True)[0]   # nothing announced: no spots
    assert "spotcall" not in build(adxo_calls=["J75K"])[0].split("WHERE", 1)[1]  # not asked


@pytest.mark.parametrize("environ,remote,expected", [
    ({}, "10.0.0.1", "10.0.0.1"),
    ({"HTTP_X_FORWARDED_FOR": "1.2.3.4, 10.0.0.2"}, "10.0.0.1", "1.2.3.4"),
    ({"HTTP_CF_CONNECTING_IP": "5.6.7.8", "HTTP_X_FORWARDED_FOR": "1.2.3.4"}, "10.0.0.1", "5.6.7.8"),
    ({"HTTP_X_REAL_IP": "9.9.9.9"}, "10.0.0.1", "9.9.9.9"),
])
def test_issue_96_visitors_are_counted_by_their_own_address(environ, remote, expected):
    manager = DataManager.__new__(DataManager)
    manager.visits = {}
    manager.increment_visitor_count(environ, remote)
    assert list(manager.visits) == [expected]


def test_issue_26_comment_filter_words():
    query, params = build(comm_inc="CQ JA", comm_exc="POTA")
    assert query.count("comment LIKE ?") == 2 and "COALESCE(comment, '') NOT LIKE ?" in query
    assert list(params[1:]) == ["%CQ%", "%JA%", "%POTA%"]
    assert query.count("?") == len(params)


def test_issue_26_comment_filter_alternatives():
    query, params = build(comm_inc="PSK|CW")
    assert "(comment LIKE ? OR comment LIKE ?)" in query and list(params[1:]) == ["%PSK%", "%CW%"]


def test_issue_26_comment_filter_is_bound_and_escaped():
    query, params = build(comm_inc="X'OR'1'='1 100%_")
    assert "X'OR" not in query
    assert list(params[1:]) == ["%X'OR'1'='1%", "%100\\%\\_%"]


@pytest.mark.parametrize("value", [123, ["a"], "a b c d e f", "x" * 31, "|".join("w" * 3 for _ in range(6))])
def test_issue_26_invalid_comment_filter(value):
    assert build(comm_inc=value)[0] == "" and build(comm_exc=value)[0] == ""


def test_issue_26_empty_comment_filter_changes_nothing():
    assert build(comm_inc="", comm_exc=" ") == build()


def test_websdr_icon_follows_the_configuration():
    from lib import constants as CONST

    assert CONST.websdr_url({}) == CONST.DEFAULT_WEBSDR_URL
    assert CONST.websdr_url({"websdr_enabled": True, "websdr_url": "http://x/{freq}"}) == "http://x/{freq}"
    assert CONST.websdr_url({"websdr_enabled": False}) == ""
    assert CONST.websdr_url({"websdr_enabled": "false"}) == ""
    assert CONST.websdr_url({"websdr_url": ""}) == ""
