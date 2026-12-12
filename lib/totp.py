"""One-time codes of an authenticator app (TOTP, RFC 6238: 6 digits, 30 seconds, HMAC-SHA1), with the standard library.

The secret never leaves the site: the QR code is drawn here, no external service is used.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

PERIOD = 30
DIGITS = 6
WINDOW = 1            # a code of the previous or of the next 30 seconds is accepted too (clock of the phone)
RECOVERY_CODES = 8


def new_secret():
    """A random secret of 160 bits in base32, as the apps want it."""
    return base64.b32encode(secrets.token_bytes(20)).decode()


def _code(secret, step):
    key = base64.b32decode(secret, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 10 ** DIGITS
    return f"{number:0{DIGITS}d}"


def verify(secret, code, last_step=0, now=None):
    """The step (30-second counter) of a right code that has not been used yet, or None.

    A step that is not newer than `last_step` is refused: a code seen by somebody cannot be used twice.
    """
    code = "".join((code or "").split())
    if len(code) != DIGITS or not code.isdigit():
        return None
    current = int((time.time() if now is None else now) // PERIOD)
    for step in range(current - WINDOW, current + WINDOW + 1):
        if step > last_step and hmac.compare_digest(_code(secret, step), code):
            return step
    return None


def uri(secret, username, issuer):
    """The address that the QR code contains (otpauth://), understood by the authenticator apps."""
    label = quote(f"{issuer}:{username}", safe="")
    return (f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer, safe='')}"
            f"&algorithm=SHA1&digits={DIGITS}&period={PERIOD}")


def qr_svg(text):
    """The QR code as an inline SVG (drawn here, nothing is sent to a third party)."""
    import segno
    return segno.make(text, error="m").svg_inline(scale=1, border=2, omitsize=True,
                                                  svgclass="qr-code", lineclass="qr-code-path")


def new_recovery_codes():
    """Codes to use once if the phone is lost: ['abcde-fghij', ...]."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return ["".join(secrets.choice(alphabet) for _ in range(5)) + "-" + "".join(secrets.choice(alphabet) for _ in range(5))
            for _ in range(RECOVERY_CODES)]


def hash_recovery_code(code):
    """Recovery codes are kept only as hashes (they have 50 bits, so a fast hash is enough with the limit of attempts)."""
    normal = "".join((code or "").lower().split()).replace("-", "")
    return hashlib.sha256(("recovery:" + normal).encode()).hexdigest()
