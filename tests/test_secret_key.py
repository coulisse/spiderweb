import os
import stat

import pytest

from lib.secret_key import ENV_VAR, load_secret_key


def test_key_is_created_once_and_kept(tmp_path):
    path = str(tmp_path / "data" / "secret_key")
    first = load_secret_key(path, environ={})
    assert len(first) >= 32
    assert load_secret_key(path, environ={}) == first
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_environment_overrides_the_file(tmp_path):
    path = str(tmp_path / "secret_key")
    assert load_secret_key(path, environ={ENV_VAR: "x" * 40}) == "x" * 40
    assert not os.path.exists(path)


def test_short_environment_key_is_refused(tmp_path):
    with pytest.raises(ValueError):
        load_secret_key(str(tmp_path / "k"), environ={ENV_VAR: "short"})


def test_unusable_file_is_replaced(tmp_path):
    path = tmp_path / "secret_key"
    path.write_text("short\n")
    key = load_secret_key(str(path), environ={})
    assert len(key) >= 32 and path.read_text().strip() == key
