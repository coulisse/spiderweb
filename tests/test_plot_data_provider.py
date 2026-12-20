import logging

import pytest

from lib import plot_data_provider as pdp


class Boom(Exception):
    pass


class FakeProvider(pdp.BaseDataProvider):
    RESPONSE_KEY = "things"
    REFRESH_SECONDS = 3600

    def __init__(self, results):
        self.results = list(results)
        super().__init__(logging.getLogger("t"), None, [], [])

    def _build(self):
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def test_data_have_the_same_shape_as_before():
    provider = FakeProvider([{"a": 1}])
    data = provider.get_data()
    assert data["things"] == {"a": 1} and data["last_refresh"] is not None


def test_a_failed_refresh_keeps_the_previous_data_and_does_not_stop_the_next_ones():
    provider = FakeProvider([{"a": 1}, Boom("db down"), {"a": 2}])
    provider.refresh()
    assert provider.get_data()["things"] == {"a": 1}
    provider.refresh()
    assert provider.get_data()["things"] == {"a": 2}


def test_a_failure_at_start_gives_empty_data_instead_of_stopping_the_application():
    provider = FakeProvider([Boom("db down")])
    assert provider.get_data() == {"last_refresh": None, "things": {}}


def test_continent_data_is_found_by_continent():
    class Continents(pdp.ContinentsBandsProvider):
        def __init__(self):
            pdp.BaseDataProvider.__init__(self, logging.getLogger("t"), None, {"continents": []}, {"bands": []})

        def _build(self):
            return {"EU": {"x": 1}}

    provider = Continents()
    assert provider.get_data("EU")["band activity"] == {"x": 1}
    assert provider.get_data("XX") is None


# ---- the SQL of the charts has only placeholders; the values of the json files are parameters
BANDS = [{"id": "20", "min": 14000, "max": 14350}, {"id": "40", "min": 7000, "max": 7200}]
CONTINENTS = [{"id": "EU", "cq": "14,15,16"}, {"id": "NA", "cq": "1,2"}]


def test_case_by_band_binds_every_value():
    sql, params = pdp.case_by_band(BANDS, ["20", "40"])
    assert sql == "CASE WHEN freq BETWEEN ? AND ? THEN ? WHEN freq BETWEEN ? AND ? THEN ?"
    assert params == [14000.0, 14350.0, "20", 7000.0, 7200.0, "40"]


def test_case_by_cq_binds_every_value():
    sql, params = pdp.case_by_cq("spotcq", CONTINENTS)
    assert sql == "CASE WHEN spotcq IN (?,?,?) THEN ? WHEN spotcq IN (?,?) THEN ?"
    assert params == [14, 15, 16, "EU", 1, 2, "NA"]


@pytest.mark.parametrize("band", [
    {"id": "x", "min": "1; DROP TABLE spot", "max": 2},
    {"id": "x", "min": 1, "max": None},
])
def test_a_band_with_a_frequency_that_is_not_a_number_is_refused(band):
    with pytest.raises((ValueError, TypeError)):
        pdp.case_by_band([band], ["x"])


def test_a_cq_zone_that_is_not_a_number_is_refused():
    with pytest.raises(ValueError):
        pdp.case_by_cq("spotcq", [{"id": "EU", "cq": "14) OR (1=1"}])


class FakeQueryManager:
    def __init__(self):
        self.calls = []

    def qry(self, sql, params=()):
        self.calls.append((sql, list(params)))

    def get_data(self):
        return []

    def get_headers(self):
        return []


def test_the_queries_of_the_charts_never_contain_a_value_of_the_files():
    qm = FakeQueryManager()
    hostile = [{"id": 'a" OR 1=1 --', "min": 1, "max": 2}]
    pdp.HourBand(logging.getLogger("t"), qm, {"bands": hostile})
    pdp.ContinentsBandsProvider(logging.getLogger("t"), qm, {"continents": CONTINENTS}, {"bands": hostile})
    assert len(qm.calls) == 2
    for sql, params in qm.calls:
        assert "OR 1=1" not in sql and sql.count("?") == len(params)
        assert 'a" OR 1=1 --' in params


def test_a_failed_refresh_is_retried_soon_not_after_the_whole_period(monkeypatch):
    delays = []

    class FakeTimer:
        def __init__(self, delay, fn):
            delays.append(delay)
            self.daemon = False

        def start(self):
            pass

        def cancel(self):
            pass

    monkeypatch.setattr(pdp.threading, "Timer", FakeTimer)
    FakeProvider([Boom("db down")])
    FakeProvider([{"a": 1}])
    assert delays == [FakeProvider.RETRY_SECONDS, FakeProvider.REFRESH_SECONDS]


def test_a_query_that_did_not_run_is_an_error_of_the_refresh():
    class Qm:
        failed = True

    provider = FakeProvider([{"a": 1}])
    provider.qm = Qm()
    with pytest.raises(RuntimeError):
        provider._query_ok()


def test_a_stopped_provider_does_not_refresh_again():
    provider = FakeProvider([{"a": 1}, {"a": 2}])
    provider.stop()
    provider.refresh()
    assert provider.get_data()["things"] == {"a": 1}
