import json
import logging

import pytest

from lib.cty import prefix_table
from lib.spotmode import spot_mode

MODES = json.load(open("cfg/modes.json"))


@pytest.mark.parametrize("comment,freq,expected", [
    ("tnx FT8 73", 14074.0, "FT8"),
    ("CQ", 14074.0, "FT8"),
    ("", 7048.0, "FT4"),
    ("PSK31 cq", 14070.5, "PSK"),
    ("loud", 14025.0, "CW"),
    ("loud", 14200.0, "SSB"),
    ("", 14090.0, "DIGI"),
    ("", 999999.0, ""),
    (None, 14025.0, "CW"),
    ("USB", 7010.0, "SSB"),
])
def test_spot_mode(comment, freq, expected):
    assert spot_mode(comment, freq, MODES) == expected


def test_missing_country_does_not_break_the_table(tmp_path, caplog):
    country = tmp_path / "country.json"
    country.write_text(json.dumps({"country_codes": [{"WPX": "30", "ISO": "it", "desc": "Italy"}]}))
    table = {"I": {"country": "Italy"}, "XX": {"country": "Newland"}, "XY": {"country": "Newland"}}
    holder = prefix_table.__new__(prefix_table)  # no download of cty.dat
    holder.country_file = str(country)

    with caplog.at_level(logging.WARNING):
        holder.add_country(table)

    assert table["I"]["iso"] == "it"
    assert table["XX"]["iso"] == "xx" and table["XX"]["wpx"] == ""
    assert [r.getMessage() for r in caplog.records].count('country "Newland" not found in cfg/country.json') == 1


class FakeResponse:
    def __init__(self, content=b"", status=200):
        self.content, self.status = content, status

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")


def test_download_has_a_timeout_and_replaces_the_file(tmp_path, monkeypatch):
    local = tmp_path / "cty.dat"
    local.write_bytes(b"old")
    seen = {}

    def fake_get(url, **kwargs):
        seen.update(kwargs)
        return FakeResponse(b"new data")

    monkeypatch.setattr("lib.cty.requests.get", fake_get)
    holder = prefix_table.__new__(prefix_table)
    assert holder.download_cty("http://example.test/cty.dat", str(local)) == 0
    assert seen["timeout"] > 0
    assert local.read_bytes() == b"new data" and not (tmp_path / "cty.dat.part").exists()


@pytest.mark.parametrize("failure", [FakeResponse(b"<html>error</html>", 503), TimeoutError("too slow")])
def test_a_failed_download_keeps_the_old_file(tmp_path, monkeypatch, failure):
    local = tmp_path / "cty.dat"
    local.write_bytes(b"old")

    def fake_get(url, **kwargs):
        if isinstance(failure, Exception):
            raise failure
        return failure

    monkeypatch.setattr("lib.cty.requests.get", fake_get)
    holder = prefix_table.__new__(prefix_table)
    assert holder.download_cty("http://example.test/cty.dat", str(local)) == 1
    assert local.read_bytes() == b"old"
