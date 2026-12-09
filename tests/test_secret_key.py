import json
import os
import stat

import pytest

from lib.secret_key import DAY, ENV_VAR, KeyRing


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def ring(tmp_path, clock=None, **kwargs):
    return KeyRing(str(tmp_path / "data" / "keys.json"), environ={}, clock=clock or Clock(), **kwargs)


def test_key_is_created_once_and_kept(tmp_path):
    first = ring(tmp_path)
    assert len(first.current) >= 32 and first.fallbacks == []
    assert ring(tmp_path).current == first.current
    assert stat.S_IMODE(os.stat(first.path).st_mode) == 0o600


def test_environment_key_is_fixed_and_never_saved(tmp_path):
    fixed = KeyRing(str(tmp_path / "keys.json"), environ={ENV_VAR: "x" * 40}, clock=Clock())
    assert fixed.current == "x" * 40 and fixed.fallbacks == []
    assert fixed.rotate_if_due(3600) is False
    assert not os.path.exists(fixed.path)


def test_short_environment_key_is_refused(tmp_path):
    with pytest.raises(ValueError):
        KeyRing(str(tmp_path / "k"), environ={ENV_VAR: "short"})


def test_unusable_file_is_replaced(tmp_path):
    path = tmp_path / "data" / "keys.json"
    path.parent.mkdir()
    path.write_text("{ not json")
    assert len(ring(tmp_path).current) >= 32


def test_key_is_not_rotated_before_the_period(tmp_path):
    clock = Clock()
    keys = ring(tmp_path, clock)
    clock.now += 29 * DAY
    assert keys.rotate_if_due(12 * 3600) is False and keys.fallbacks == []


def test_rotation_keeps_the_old_key_while_sessions_can_still_use_it(tmp_path):
    clock = Clock()
    keys = ring(tmp_path, clock)
    old = keys.current
    clock.now += 31 * DAY
    assert keys.rotate_if_due(12 * 3600) is True
    assert keys.current != old and keys.fallbacks == [old]
    assert ring(tmp_path, clock).fallbacks == [old]  # saved


def test_old_keys_are_forgotten_when_no_session_can_use_them(tmp_path):
    clock = Clock()
    keys = ring(tmp_path, clock)
    old = keys.current
    clock.now += 31 * DAY
    keys.rotate_if_due(12 * 3600)
    clock.now += 2 * DAY  # more than 12 hours + the margin since the rotation
    assert keys.rotate_if_due(12 * 3600) is True
    assert keys.fallbacks == [] and old not in json.dumps(json.load(open(keys.path)))


def test_a_long_session_lifetime_keeps_the_old_keys_longer(tmp_path):
    clock = Clock()
    keys = ring(tmp_path, clock)
    clock.now += 31 * DAY
    keys.rotate_if_due(30 * DAY)
    clock.now += 20 * DAY
    keys.rotate_if_due(30 * DAY)
    assert len(keys.fallbacks) == 1
