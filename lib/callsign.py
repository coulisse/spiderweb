"""Callsigns and email addresses of the registrations."""
import re

# prefix (one to three characters, at least one letter), a digit, suffix of one to four letters: IU1BOW, 3DA0XX, K1A.
# Portable forms with "/" (IU1BOW/P) are not accepted: the account is for the base callsign.
CALLSIGN = re.compile(r"^(?=[A-Z0-9]{0,2}[A-Z])[A-Z0-9]{1,3}[0-9][A-Z]{1,4}$")
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")


def clean_callsign(value):
    return (value or "").strip().upper()


def valid_callsign(value):
    return bool(CALLSIGN.match(value))


def known_prefix(prefixes, callsign):
    """True if the prefix of the callsign is in the table of the countries (cty). Without a table: True."""
    if prefixes is None:
        return True
    try:
        return prefixes.find(callsign).get("country") != "unknown country"
    except Exception:   # the table is not loaded: the callsign is not refused because of that
        return True


def valid_email(value):
    return len(value) <= 100 and bool(EMAIL.match(value))
