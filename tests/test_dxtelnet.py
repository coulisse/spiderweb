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
