import pytest

from lib import spot_send
from lib.spot_send import MAX_COMMENT, SpotLimiter, build_spot, spotter_callsign, valid_dx_call

BANDS = [{"id": "20", "min": 14000.0, "max": 14350.0}, {"id": "40", "min": 7000.0, "max": 7200.0}]


def spot(call="IU1BOW", freq="14074", comment="FT8 -12 dB"):
    return build_spot(call, freq, comment, BANDS)


def test_a_valid_spot_becomes_a_dx_command_with_the_comment_as_typed():
    assert spot() == ("dx 14074.0 IU1BOW FT8 -12 dB", None)
    assert spot(call=" iu1bow ", freq="7030,5", comment="")[0] == "dx 7030.5 IU1BOW"
    assert spot(call="3b8/iu1bow")[0].startswith("dx 14074.0 3B8/IU1BOW")
    assert spot(call="IU1BOW2")[0].startswith("dx 14074.0 IU1BOW2 ")


@pytest.mark.parametrize("call", ["IU12", "IU1BOW2", "K1A", "3DA0XX", "IU1BOW/P"])
def test_callsigns_with_digits_in_the_suffix(call):
    assert valid_dx_call(call) is (call != "IU12")


@pytest.mark.parametrize("call", ["", "IU1", "HELLO", "12345", "IU1BOW\nsh/who", "IU1 BOW", "A" * 13, "IU1BOW;", "//IU1BOW", "A1", "IU1BOW/"])
def test_invalid_callsigns_are_refused(call):
    assert spot(call=call)[0] is None


@pytest.mark.parametrize("freq", ["", "abc", "14074 sh/who", "-14074", "1e5", "14074.123", "100", "14400", "1"])
def test_invalid_frequencies_or_out_of_the_bands_are_refused(freq):
    assert spot(freq=freq)[0] is None


@pytest.mark.parametrize("comment", ["line\nsh/who", "tab\there", "café", "\x00", "a\rb"])
def test_comments_cannot_carry_control_characters(comment):
    command, problem = spot(comment=comment)
    assert command is None and "letters" in problem


def test_the_comment_can_use_the_whole_room_of_a_spot_line():
    assert MAX_COMMENT == 30
    assert spot(comment="x" * 30)[0].endswith(" " + "x" * 30)
    assert "at most 30" in spot(comment="x" * 31)[1]


def test_spaces_and_newlines_around_the_values_are_removed_not_sent():
    command = spot(call="IU1BOW\n", freq=" 14074\n", comment="ok\n")[0]
    assert command == "dx 14074.0 IU1BOW ok"


def test_only_one_line_reaches_the_cluster():
    for call, freq, comment in [("IU1BOW", "14074", "ok"), ("IU1BOW", "14074.5", "a b c")]:
        assert "\n" not in spot(call, freq, comment)[0] and "\r" not in spot(call, freq, comment)[0]


class User:
    def __init__(self, username, callsign=None):
        self.username, self.callsign = username, callsign


def test_the_spotter_is_the_callsign_or_a_username_that_is_a_callsign():
    assert spotter_callsign(User("whatever", "iu1abc")) == "IU1ABC"
    assert spotter_callsign(User("iu1abc")) == "IU1ABC"
    assert spotter_callsign(User("admin")) is None


def test_limits_for_user_and_site_and_repeated_spots():
    now = [0.0]
    limiter = SpotLimiter(per_user=2, per_user_window=600, site=3, site_window=3600, repeat_window=300, clock=lambda: now[0])
    assert limiter.check("a", ("14074.0", "X1AA")) is None
    limiter.record("a", ("14074.0", "X1AA"))
    assert "few minutes" in limiter.check("b", ("14074.0", "X1AA"))        # the same spot, from anybody
    limiter.record("a", ("14074.0", "X1AB"))
    assert "You have sent too many" in limiter.check("a", ("14074.0", "X1AC"))
    limiter.record("b", ("7030.0", "X1AD"))
    assert "This site has sent too many" in limiter.check("c", ("7040.0", "X1AE"))
    now[0] = 4000
    assert limiter.check("a", ("14074.0", "X1AA")) is None


def test_the_answer_of_the_cluster_is_cleaned_and_judged(monkeypatch):
    async def fake(host, port, user, password, command):
        return "Sorry, you   are not\nallowed" + "!" * 400
    monkeypatch.setattr(spot_send, "send_command", fake)
    accepted, reply = spot_send.send_to_cluster({"telnet_host": "h", "telnet_port": "1", "telnet_user": "u"}, "dx 1 A")
    assert not accepted and len(reply) == spot_send.REPLY_LIMIT and reply.startswith("Sorry, you are not allowed")


def test_the_password_of_the_cluster_is_one_line_of_printable_characters():
    from lib.spot_send import check_cluster_password
    assert check_cluster_password("s3cret!") is None
    assert check_cluster_password("x" * 50) is None
    for bad in ("two words", "line\nbreak", "tab\t", "x" * 51, "caffè"):
        assert check_cluster_password(bad) is not None


def test_what_the_user_is_told_when_the_cluster_does_not_let_them_in():
    from lib.spot_send import login_problem
    assert "already connected" in login_problem("Sorry IU1ABC you are connected to me on another port")
    assert login_problem("The cluster did not accept the password.") == "The cluster did not accept the password."
    assert login_problem("Sorry").startswith("The cluster did not let you in")
