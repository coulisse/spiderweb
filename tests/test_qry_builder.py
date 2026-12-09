"""Tests for lib/qry_builder.py. Run with: uv run pytest"""
import logging
import unittest

from lib.qry_builder import query_build, query_build_callsign

BANDS = {"bands": [{"id": "20", "min": 14000.0, "max": 14350.0}]}
MODES = {"modes": [
    {"id": "cw", "freq": [{"min": 14000.0, "max": 14070.0}]},
    {"id": "digi-ft8", "freq": [{"min": 14074.0, "max": 14077.0}]},
    {"id": "digi-ft4", "freq": [{"min": 14080.0, "max": 14083.0}]},
]}
CONTINENTS = {"continents": [{"id": "EU", "cq": "14,15,16"}]}
PAYLOAD = "X' OR '1'='1"
LOGGER = logging.getLogger("test")
logging.disable(logging.CRITICAL)


def build(**parameters):
    parameters.setdefault("lr", 0)
    return query_build(LOGGER, parameters, BANDS, MODES, CONTINENTS)


class TestInjection(unittest.TestCase):
    def assert_bound(self, query, params):
        self.assertNotIn(PAYLOAD, query)
        self.assertEqual(query.count("?"), len(params))

    def test_callsign_is_bound(self):
        query, params = query_build_callsign(LOGGER, PAYLOAD)
        self.assert_bound(query, params)
        self.assertEqual(params, (PAYLOAD, PAYLOAD))

    def test_dxcalls_are_bound(self):
        query, params = build(dxcalls=["IU1BOW", PAYLOAD])
        self.assert_bound(query, params)
        self.assertEqual(params, (0, "IU1BOW", PAYLOAD))

    def test_cq_and_last_rowid_are_not_interpolated(self):
        query, params = build(lr=PAYLOAD, cqdeInput=PAYLOAD, cqdxInput=PAYLOAD)
        self.assert_bound(query, params)
        self.assertEqual(params, (0,))


class TestRejectedInput(unittest.TestCase):
    def test_invalid_callsign(self):
        for value in ("A" * 15, "", None, 12, ["IU1BOW"]):
            self.assertEqual(query_build_callsign(LOGGER, value), ("", ()), value)

    def test_invalid_dxcalls(self):
        for value in ("IU1BOW", [1], [None], ["A" * 15]):
            self.assertEqual(build(dxcalls=value), ("", ()), value)

    def test_unknown_band(self):
        self.assertEqual(build(band=["nope"]), ("", ()))


class TestFilters(unittest.TestCase):
    def test_cq_filter(self):
        query, params = build(lr="7", cqdeInput="14", cqdxInput="25")
        self.assertIn("spottercq = ?", query)
        self.assertIn("spotcq = ?", query)
        self.assertEqual(params, (7, 14, 25))

    def test_all_filters_together(self):
        query, params = build(
            dxcalls=["IU1BOW"], band=["20"], mode=["cw"], exclft8=True,
            exclft4=True, de_re=["EU"], dx_re=["EU"],
        )
        for fragment in ("spotcall IN (?)", "freq BETWEEN 14000.0 AND 14350.0",
                         "NOT LIKE '%FT8%'", "NOT LIKE '%FT4%'",
                         "spottercq IN (14,15,16)", "spotcq IN (14,15,16)",
                         "ORDER BY rowid desc limit 50"):
            self.assertIn(fragment, query)
        self.assertEqual(params, (0, "IU1BOW"))


if __name__ == "__main__":
    unittest.main()


def test_a_request_without_last_rowid_starts_from_zero():
    import logging
    from lib.qry_builder import query_build

    query, params = query_build(logging.getLogger("t"), {}, {"bands": []}, {"modes": []}, {"continents": []})
    assert params[0] == 0 and "rowid > ?" in query
