import telnetlib3
import asyncio
import struct
import logging
import re  

def parse_who(lines):
    lines = lines.splitlines()
    logging.debug(f"Response to 'who': {lines}")
    row_headers = ("callsign", "type", "state", "started", "name", "average_rtt", "link")
    payload = []

    filler = " " * 50
    # Skip the first line (header) and the last line (prompt)
    for i in range(1, len(lines) - 1):
        line = lines[i].lstrip()
        
        # Skip the header line if it exists
        if line.startswith("Callsign"):
            continue  # Skip this line

        logging.debug(f"line ({i}): {line}")
        line_parts = line.split(" ", 1)
        first_part = line_parts[0]
        second_part = line_parts[1]
        ln = len(second_part)

        try:
            if ln > 32:
                fields = [first_part]
                second_part += filler
                fieldstruct = struct.Struct("10s 8s 18s 11s 2x 5s")
                fields += list(fieldstruct.unpack_from(second_part.encode()))
                fields = [f.decode('utf-8').strip() if isinstance(f, bytes) else f.strip() for f in fields]  
                payload.append(dict(zip(row_headers, fields)))
        except Exception as e1:
            logging.error(e1)
    return payload

# DXSpider default prompt ("... dxspider >") or a custom one such as "N0CALL-3>"
WAIT_LOGIN = b"login:"
WAIT_PASS = b"password:"
WAIT_FOR = re.compile(rb"dxspider >|(?:^|\n)[A-Z0-9/]+(?:-\d+)?>")
# after the callsign the node asks for the password (only if the user has one) or shows the prompt
WAIT_PASS_OR_PROMPT = re.compile(rb"password:|dxspider >|(?:^|\n)[A-Z0-9/]+(?:-\d+)?>", re.IGNORECASE)


PASSWORD_REFUSED = "The cluster did not accept the password."
# DXSpider holds the spots of a user who is new on the node (not registered, no privileges) in a queue of the session and
# publishes them when its cycle runs. A session closed at once loses them: it stays open for these seconds.
SLUG_HOLD = 3


class ClusterLoginError(Exception):
    """The cluster did not let the user in; the text says why."""


async def _login(reader, writer, user, password):
    """Log in to the cluster and wait for the prompt. False if the password was asked and never came."""
    await reader.readuntil(WAIT_LOGIN)
    writer.write(user.encode('utf-8') + b'\n')
    if password:
        try:
            await asyncio.wait_for(reader.readuntil(WAIT_PASS), timeout=5)
            writer.write(password.encode('utf-8') + b'\n')
        except asyncio.TimeoutError:
            logging.error("Timeout waiting for password prompt")
            return False
    await reader.readuntil_pattern(WAIT_FOR)
    logging.debug("Login successful")
    return True


async def send_command(host, port, user, password, command):
    """Log in with the telnet user of the node, send one command, and return the answer of the cluster."""
    reader, writer = await telnetlib3.open_connection(host, port, encoding=None)
    try:
        if not await _login(reader, writer, user, password):
            return "Login timeout"
        writer.write(command.encode('ascii') + b'\n')
        answer = await asyncio.wait_for(reader.readuntil_pattern(WAIT_FOR), timeout=10)
        lines = answer.decode('utf-8', errors='replace').splitlines()
        return "\n".join(lines[:-1])   # the last line is the prompt
    finally:
        writer.close()
        reader.feed_eof()


async def _read_until(reader, pattern, timeout=10):
    """What the cluster says until the pattern. ClusterLoginError, with what it said, if it closes or is silent."""
    try:
        return await asyncio.wait_for(reader.readuntil_pattern(pattern), timeout=timeout)
    except asyncio.IncompleteReadError as e:
        text = " ".join(e.partial.decode("utf-8", errors="replace").split())
        raise ClusterLoginError(text or "The cluster closed the connection.")
    except asyncio.TimeoutError:
        raise ClusterLoginError("The cluster did not answer.")


async def send_command_as_user(host, port, call, password, command, hold=SLUG_HOLD):
    """Log in to the cluster with the callsign of a user, send one command in the name of that user, and return
    the answer. The cluster asks for a password only if the user has set one on the cluster: then the password is
    needed. It is sent to the cluster and never kept or written in the logs."""
    reader, writer = await telnetlib3.open_connection(host, port, encoding=None)
    try:
        try:
            await asyncio.wait_for(reader.readuntil(WAIT_LOGIN), timeout=10)
        except (asyncio.IncompleteReadError, asyncio.TimeoutError):
            raise ClusterLoginError("The cluster did not ask for the callsign.")
        writer.write(call.encode('ascii') + b'\n')
        answer = await _read_until(reader, WAIT_PASS_OR_PROMPT)
        if answer.rstrip().lower().endswith(WAIT_PASS):
            if not password:
                raise ClusterLoginError("The cluster asks for a password: type the one that you set on the cluster.")
            writer.write(password.encode('utf-8') + b'\n')
            try:
                await _read_until(reader, WAIT_FOR)
            except ClusterLoginError as e:
                raise ClusterLoginError(PASSWORD_REFUSED
                                        if "sorry" in str(e).lower() else str(e))
        writer.write(command.encode('ascii') + b'\n')
        answer = await asyncio.wait_for(reader.readuntil_pattern(WAIT_FOR), timeout=10)
        await asyncio.sleep(hold)       # the cluster publishes the spot while the session is open
        lines = answer.decode('utf-8', errors='replace').splitlines()
        return "\n".join(lines[:-1])   # the last line is the prompt
    finally:
        writer.close()
        reader.feed_eof()


async def fetch_who_and_version(host, port, user, password=None):
    logging.debug(f"Connecting to {host}:{port} for WHO and SH/VERSION")
    reader, writer = await telnetlib3.open_connection(host, port, encoding=None)
    who_data = ""
    version_info = "Unknown"

    try:
        if not await _login(reader, writer, user, password):
            return [], "Login timeout"

        writer.write(b'who\n')
        who_response = await reader.readuntil_pattern(WAIT_FOR)
        who_data = who_response.decode('utf-8')

        writer.write(b'sh/version\n')
        version_response = await reader.readuntil_pattern(WAIT_FOR)
        res = version_response.decode('utf-8').strip().splitlines()
        logging.debug(f"Full SH/VERSION Response:\n{res}")

        for line in res:
            logging.debug(f"Processing Line: {line}")
            match = re.search(r"DXSpider v([\d.]+) \(build (\d+)", line)
            if match:
                version_info = f"DXSpider v{match.group(1)} build {match.group(2)}"
                logging.debug(f"Extracted DXSpider Version: {version_info}")
                break
        else:
            logging.debug("No valid DXSpider version found in the response.")

    except EOFError:
        logging.error("End of buffer reached unexpectedly")
    except Exception as e:
        logging.error(f"Error retrieving WHO and version info: {e}")
    finally:
        writer.close()
        reader.feed_eof()
        logging.debug("Connection closed")

    return parse_who(who_data), version_info
