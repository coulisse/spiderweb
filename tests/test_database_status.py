import logging

from lib.datamanager import DataManager


class FakeQm:
    def __init__(self):
        self.up = True
        self.calls = 0

    def ping(self):
        self.calls += 1
        return self.up


def manager(qm):
    data = DataManager.__new__(DataManager)
    data.qm = qm
    data.logger = logging.getLogger("t")
    data._init_reload_state()
    return data


def test_the_state_is_kept_for_a_few_seconds_then_asked_again(monkeypatch):
    qm = FakeQm()
    data = manager(qm)
    now = [100.0]
    monkeypatch.setattr("lib.datamanager.time.monotonic", lambda: now[0])
    assert data.database_connected() is True
    qm.up = False
    assert data.database_connected() is True and qm.calls == 1      # kept
    now[0] += DataManager.DB_STATUS_SECONDS
    assert data.database_connected() is False and qm.calls == 2


def test_without_a_query_manager_the_database_is_not_connected():
    assert manager(None).database_connected() is False


def test_a_query_manager_without_engine_does_not_answer():
    from lib.qry import query_manager
    qm = query_manager({"mysql": {"user": "u", "passwd": "p", "host": "127.0.0.1:1", "db": "d"}})
    qm.close()
    assert qm.ping() is False
