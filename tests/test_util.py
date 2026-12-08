import pytest

from lib.util import check_create_path, copy_missing


def _make_defaults(tmp_path):
    src = tmp_path / "cfg"
    src.mkdir()
    (src / "bands.json").write_text("default bands")
    (src / "country.json").write_text("default country")
    (src / ".gitignore").write_text("config.json")
    return src


def test_copies_defaults_into_a_new_folder(tmp_path):
    dst = tmp_path / "local" / "cfg"

    copy_missing(_make_defaults(tmp_path), dst)

    assert sorted(p.name for p in dst.iterdir()) == ["bands.json", "country.json"]


def test_adds_missing_files_without_overwriting_existing_ones(tmp_path):
    dst = tmp_path / "local"
    dst.mkdir()
    (dst / "config.json").write_text("personal")
    (dst / "bands.json").write_text("customized")

    copy_missing(_make_defaults(tmp_path), dst)

    assert (dst / "config.json").read_text() == "personal"
    assert (dst / "bands.json").read_text() == "customized"
    assert (dst / "country.json").read_text() == "default country"


def test_check_create_path_does_not_hide_errors(tmp_path):
    (tmp_path / "file").write_text("not a folder")

    with pytest.raises(OSError):
        check_create_path(str(tmp_path / "file" / "sub"))
