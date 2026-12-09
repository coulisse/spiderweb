import pytest

from lib.registrations import MAX_PENDING, RegistrationManager, clean_callsign, valid_callsign, valid_email


@pytest.fixture
def manager(tmp_path):
    return RegistrationManager(str(tmp_path / "data" / "registrations.json"))


@pytest.mark.parametrize("callsign,valid", [("IU1BOW", True), ("K1A", True), ("4U1UN", True), ("OE5JFE", True),
                                            ("AB", False), ("ABCDEF", False), ("123456", False), ("IU1/BOW", False),
                                            ("IU1BOW'--", False), ("IU 1BOW", False), ("A" * 11 + "1", False)])
def test_callsign_rules(callsign, valid):
    assert valid_callsign(callsign) is valid


def test_callsign_is_normalised():
    assert clean_callsign("  iu1bow ") == "IU1BOW" and clean_callsign(None) == ""


@pytest.mark.parametrize("email,valid", [("a@b.it", True), ("corrado@example.org", True), ("no-at.it", False),
                                         ("a b@c.it", False), ("a@b", False), ("a@b.c", False), ("x" * 100 + "@b.it", False)])
def test_email_rules(email, valid):
    assert valid_email(email) is valid


def test_add_list_and_take(manager):
    assert manager.pending() == []
    assert manager.add("IU1BOW", "a@b.it")
    assert manager.add("OE5JFE", "c@d.at")
    assert [r["callsign"] for r in manager.pending()] == ["IU1BOW", "OE5JFE"]

    entry = manager.take(manager.pending()[0]["id"])

    assert entry["callsign"] == "IU1BOW"
    assert [r["callsign"] for r in manager.pending()] == ["OE5JFE"]   # the email of the answered request is gone
    assert manager.take(entry["id"]) is None


def test_same_callsign_is_stored_once(manager):
    manager.add("IU1BOW", "a@b.it")
    assert manager.add("IU1BOW", "other@b.it")
    assert len(manager.pending()) == 1


def test_requests_are_limited(manager):
    for number in range(MAX_PENDING):
        assert manager.add(f"IU{number}AAA", "a@b.it")
    assert manager.add("OE5JFE", "a@b.it") is False


def test_damaged_file_is_ignored(manager):
    manager.add("IU1BOW", "a@b.it")
    open(manager.path, "w").write("{not json")
    assert manager.pending() == []
    assert manager.add("OE5JFE", "a@b.it")
