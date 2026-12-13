"""The data objects are built again in the background after a change of the configuration."""
import threading
import time

from lib.datamanager import DataManager


class Logger:
    def error(self, *args): pass
    def info(self, *args): pass
    def warning(self, *args): pass


def manager(init):
    dm = object.__new__(DataManager)
    dm.logger = Logger()
    dm._init_reload_state()
    dm._init_data_objects = init
    return dm


def wait_until_idle(dm, seconds=5):
    end = time.time() + seconds
    while dm.reloading and time.time() < end:
        time.sleep(0.01)
    assert not dm.reloading


def test_the_caller_does_not_wait_for_the_reload():
    go, started = threading.Event(), threading.Event()
    calls = []

    def slow():
        started.set()
        go.wait(5)
        calls.append(1)

    dm = manager(slow)
    dm.reload_in_background()                  # returns at once
    assert started.wait(5) and dm.reloading and not calls
    go.set()
    wait_until_idle(dm)
    assert calls == [1] and dm.reload_error is None


def test_a_request_during_the_reload_makes_it_run_once_more():
    go, started = threading.Event(), threading.Event()
    calls = []

    def slow():
        calls.append(1)
        started.set()
        go.wait(5)

    dm = manager(slow)
    dm.reload_in_background()
    assert started.wait(5)
    dm.reload_in_background()                  # asked while running: no second thread, one more run at the end
    dm.reload_in_background()                  # asked again: still only one more run
    go.set()
    wait_until_idle(dm)
    assert len(calls) == 2


def test_a_failed_reload_says_why_and_does_not_stay_busy():
    def broken():
        raise RuntimeError("database not reachable")

    dm = manager(broken)
    dm.reload_in_background()
    wait_until_idle(dm)
    assert dm.reload_error == "database not reachable"
    dm._init_data_objects = lambda: None       # the next one works and clears the error
    dm.reload_in_background()
    wait_until_idle(dm)
    assert dm.reload_error is None
