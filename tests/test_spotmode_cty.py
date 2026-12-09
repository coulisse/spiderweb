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
