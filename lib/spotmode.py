"""Operating mode of a spot, from the comment and from the frequency.

The idea of showing the mode of each spot comes from the wifi75/spiderweb fork (IU3CYV);
this is a new implementation that uses the band plan of cfg/modes.json.
"""
import re

# the comment is more reliable than the frequency, so it is checked first
COMMENT_WORDS = (
    ("FT8", re.compile(r"\bft8\b", re.I)),
    ("FT4", re.compile(r"\bft4\b", re.I)),
    ("JS8", re.compile(r"\bjs8", re.I)),
    ("RTTY", re.compile(r"\brtty\b", re.I)),
    ("PSK", re.compile(r"\bpsk\d*\b", re.I)),
    ("SSTV", re.compile(r"\bsstv\b", re.I)),
    ("WSPR", re.compile(r"\bwspr\b", re.I)),
    ("CW", re.compile(r"\bcw\b", re.I)),
    ("SSB", re.compile(r"\b(ssb|usb|lsb)\b", re.I)),
    ("FM", re.compile(r"\bfm\b", re.I)),
)

# narrower sub-bands first: FT8 lies inside the digital part of the band
FREQUENCY_MODES = (("digi-ft8", "FT8"), ("digi-ft4", "FT4"), ("digi", "DIGI"), ("cw", "CW"), ("phone", "SSB"))


def spot_mode(comment, freq, modes_frequencies):
    """Return the mode label of a spot, or '' if it cannot be told."""
    for label, pattern in COMMENT_WORDS:
        if comment and pattern.search(comment):
            return label
    ranges = {item["id"]: item["freq"] for item in modes_frequencies.get("modes", [])}
    for mode_id, label in FREQUENCY_MODES:
        if any(r["min"] <= freq < r["max"] for r in ranges.get(mode_id, ())):
            return label
    return ""
