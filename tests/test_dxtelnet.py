import asyncio

import pytest

pytest.importorskip("telnetlib3")
from lib.dxtelnet import fetch_who_and_version  # noqa: E402

WHO = (
    "who\r\n"
    "  Callsign Type      State    Started           Name     Ave RTT Link\r\n"
    "    SQ3MZM USER LOCL prompt    7-May-2025 1415Z Tom              127.0.0.1\r\n"
)
VERSION = "sh/version\r\nDXSpider v1.57 (build 633) running\r\n"


def fetch_from_node(prompt):
    """Run the fetch against a minimal fake node that uses the given prompt."""

    async def node(reader, writer):
        writer.write(b"login: ")
        await reader.readline()
        writer.write(("Hello\r\n" + prompt).encode())
        for answer in (WHO, VERSION):
            await reader.readline()
            writer.write((answer + prompt).encode())
            await writer.drain()

    async def run():
        server = await asyncio.start_server(node, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            return await asyncio.wait_for(fetch_who_and_version("127.0.0.1", port, "N0CALL"), 20)
        finally:
            server.close()

    return asyncio.run(run())


@pytest.mark.parametrize(
    "prompt",
    ["N0CALL de SQ3MZM-3 21-May-2025 1828Z dxspider >", "SQ3MZM-3>", "SQ3MZM-3> "],
)
def test_who_and_version_with_default_and_custom_prompt(prompt):
    users, version = fetch_from_node(prompt)

    assert [user["callsign"] for user in users] == ["SQ3MZM"]
    assert version == "DXSpider v1.57 build 633"


def test_a_command_is_sent_to_the_node_and_the_answer_is_returned():
    from lib.dxtelnet import send_command
    received = []

    async def node(reader, writer):
        writer.write(b"login: ")
        received.append((await reader.readline()).strip())
        writer.write(b"Hello\r\nN0CALL de SQ3MZM-3 dxspider >")
        received.append((await reader.readline()).strip())      # the command
        writer.write(b"dx\r\nSorry, you are not allowed\r\nN0CALL de SQ3MZM-3 dxspider >")
        await writer.drain()

    async def run():
        server = await asyncio.start_server(node, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            return await asyncio.wait_for(send_command("127.0.0.1", port, "N0CALL", None, "dx 14074.0 IU1BOW FT8 de IU1ABC"), 20)
        finally:
            server.close()

    answer = asyncio.run(run())
    assert received == [b"N0CALL", b"dx 14074.0 IU1BOW FT8 de IU1ABC"]
    assert "Sorry, you are not allowed" in answer and "dxspider >" not in answer


# --- the login of a user, to send a spot in the name of the user ---

def user_login(node, password=None, command="dx 14074.0 IU1BOW FT8", hold=0):
    from lib.dxtelnet import send_command_as_user

    async def run():
        server = await asyncio.start_server(node, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            return await asyncio.wait_for(send_command_as_user("127.0.0.1", port, "IU1ABC", password, command, hold), 20)
        finally:
            server.close()

    return asyncio.run(run())


def test_a_user_without_password_on_the_cluster_logs_in_and_sends_the_command():
    received = []

    async def node(reader, writer):
        writer.write(b"login: ")
        received.append((await reader.readline()).strip())
        writer.write(b"Hello Corrado\r\nIU1ABC de N0CALL dxspider >")
        received.append((await reader.readline()).strip())
        writer.write(b"dx\r\nDX de IU1ABC: 14074.0 IU1BOW FT8\r\nIU1ABC de N0CALL dxspider >")
        await writer.drain()

    # a password that the node never asks is not sent
    answer = user_login(node, password="secret")
    assert received == [b"IU1ABC", b"dx 14074.0 IU1BOW FT8"]
    assert "DX de IU1ABC" in answer


def test_the_password_is_sent_when_the_cluster_asks_for_it():
    received = []

    async def node(reader, writer):
        writer.write(b"login: ")
        received.append((await reader.readline()).strip())
        writer.write(b"password: ")
        received.append((await reader.readline()).strip())
        writer.write(b"Hello\r\nIU1ABC de N0CALL dxspider >")
        received.append((await reader.readline()).strip())
        writer.write(b"dx\r\nOK\r\nIU1ABC de N0CALL dxspider >")
        await writer.drain()

    assert user_login(node, password="secret") == "dx\nOK"
    assert received == [b"IU1ABC", b"secret", b"dx 14074.0 IU1BOW FT8"]


def test_a_cluster_that_asks_a_password_that_was_not_given_is_an_error():
    from lib.dxtelnet import ClusterLoginError

    async def node(reader, writer):
        writer.write(b"login: ")
        await reader.readline()
        writer.write(b"password: ")
        await writer.drain()
        await asyncio.sleep(1)

    with pytest.raises(ClusterLoginError, match="asks for a password"):
        user_login(node)


def test_a_wrong_password_is_an_error():
    from lib.dxtelnet import ClusterLoginError

    async def node(reader, writer):
        writer.write(b"login: ")
        await reader.readline()
        writer.write(b"password: ")
        await reader.readline()
        writer.write(b"Sorry\r\n")
        await writer.drain()
        writer.close()

    with pytest.raises(ClusterLoginError, match="did not accept the password"):
        user_login(node, password="wrong")


def test_a_user_already_connected_to_the_node_is_refused_with_the_text_of_the_node():
    from lib.dxtelnet import ClusterLoginError

    async def node(reader, writer):
        writer.write(b"login: ")
        await reader.readline()
        writer.write(b"Sorry IU1ABC you are connected to me on another port\r\n")
        await writer.drain()
        writer.close()

    with pytest.raises(ClusterLoginError, match="another port"):
        user_login(node)


def test_the_session_of_a_user_stays_open_after_the_command_so_that_the_cluster_publishes_the_spot():
    import time
    from lib.dxtelnet import send_command_as_user
    times = {}

    async def run():
        closed = asyncio.Event()

        async def node(reader, writer):
            writer.write(b"login: ")
            await reader.readline()
            writer.write(b"Hello\r\nIU1ABC de N0CALL dxspider >")
            await reader.readline()
            times["command"] = time.monotonic()
            writer.write(b"dx\r\nDX de IU1ABC: 14074.0 IU1BOW FT8\r\nIU1ABC de N0CALL dxspider >")
            await writer.drain()
            await reader.read()                  # until the client closes the connection
            times["closed"] = time.monotonic()
            closed.set()

        server = await asyncio.start_server(node, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            await asyncio.wait_for(send_command_as_user("127.0.0.1", port, "IU1ABC", None, "dx 14074.0 IU1BOW FT8", 0.4), 20)
            await asyncio.wait_for(closed.wait(), 5)
        finally:
            server.close()

    asyncio.run(run())
    assert times["closed"] - times["command"] >= 0.4
