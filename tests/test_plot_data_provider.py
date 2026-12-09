import logging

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
