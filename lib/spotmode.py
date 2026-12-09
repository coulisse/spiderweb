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


EPSILON = 0.001  # kHz, the frequencies of the filter are inclusive (BETWEEN)


def _subtract(ranges, holes):
    """The parts of the ranges that are outside of the holes."""
    for hole in holes:
        pieces = []
        for r in ranges:
            if hole["max"] < r["min"] or hole["min"] > r["max"]:
                pieces.append(r)
                continue
            if r["min"] < hole["min"]:
                pieces.append({"min": r["min"], "max": round(hole["min"] - EPSILON, 3)})
            if r["max"] > hole["max"]:
                pieces.append({"min": round(hole["max"] + EPSILON, 3), "max": r["max"]})
        ranges = pieces
    return ranges


def exclusive_modes(modes_frequencies):
    """CW and PHONE without the digital segments, so that the filter CW does not show FT8 spots (issue #40).

    In cfg/modes.json the bands of CW and PHONE contain the digital sub-bands.
    """
    ranges = {item["id"]: item["freq"] for item in modes_frequencies["modes"]}
    digital = [r for mode_id in ("digi", "digi-ft8", "digi-ft4") for r in ranges.get(mode_id, ())]
    result = []
    for item in modes_frequencies["modes"]:
        if item["id"] in ("cw", "phone"):
            item = {**item, "freq": _subtract(list(item["freq"]), digital)}
        result.append(item)
    return {**modes_frequencies, "modes": result}
