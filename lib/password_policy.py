"""Password policy, following NIST SP 800-63B (rev. 4) for passwords used as the only factor.

Length is what counts: at least 15 characters, any character allowed (spaces and unicode too),
no composition rules (they push people to predictable patterns), but common, guessable
or context specific passwords are refused.
"""
MIN_LENGTH = 15
MAX_LENGTH = 128

# most used passwords and words of this context (checked also without digits and symbols)
COMMON = frozenset("""
password passw0rd p@ssw0rd p@ssword password1 password123 passwordpassword changeme changemenow
administrator admin adminadmin adminpassword welcome letmein letmeinplease qwerty qwertyuiop
qwertyuiopasdfghjkl asdfghjkl zxcvbnm iloveyou trustno1 monkey dragon football baseball
123456 1234567 12345678 123456789 1234567890 abc123 abcdefg spiderweb dxspider dxcluster
dxcluster123 spiderweb123 hamradio hamradio123 radioamateur
""".split())


def page_policy():
    """The rules in a form that the pages can read: the browser shows live if a password is acceptable.
    The server checks the password again, this is only a help for who types."""
    return {"min": MIN_LENGTH, "max": MAX_LENGTH, "common": sorted(COMMON)}


def _stripped(text):
    return "".join(c for c in text.lower() if c.isalpha())


def _is_sequence(text):
    """True for runs like 123456789012345 or abcdefghijklmnop."""
    steps = {ord(b) - ord(a) for a, b in zip(text, text[1:])}
    if text.isdigit():  # 9 is followed by 0
        steps = {(b - a) % 10 for b, a in ((int(y), int(x)) for x, y in zip(text, text[1:]))}
        return steps <= {1} or steps <= {9}
    return steps <= {1} or steps <= {-1}


def check_password(password, username=None, others=()):
    """Return the reason why the password is refused, or None if it is acceptable."""
    if len(password) < MIN_LENGTH:
        return f"Password must be at least {MIN_LENGTH} characters long (a passphrase of some words is fine)."
    if len(password) > MAX_LENGTH:
        return f"Password must be at most {MAX_LENGTH} characters long."
    low = password.lower()
    if low in COMMON or _stripped(password) in COMMON:
        return "This password is too common."
    if len(set(low)) < 5 or _is_sequence(low):
        return "This password is too repetitive or predictable."
    for word in (username, *others):
        if word and len(word) >= 4 and word.lower() in low:
            return "Password must not contain the username."
    return None
