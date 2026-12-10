# Query builders for the spot table.
# Every value coming from the client MUST be passed as a bound parameter ("?"),
# never concatenated. Only values read from the local json files are inlined.

import re

MAX_CALLSIGN_LEN = 14  # size of spotter / spotcall columns

SPOT_SELECT = (
    "SELECT rowid, spotter AS de, freq, spotcall AS dx, comment AS comm, time, spotdxcc from spot"
)

NO_QUERY = ("", ())


# find id  in json : ie frequency / continent
def find_id_json(json_object, name):
    return [obj for obj in json_object if obj["id"] == name][0]


def _is_callsign(value):
    if not isinstance(value, str) or not 0 < len(value) <= MAX_CALLSIGN_LEN:
        return False
    return not _has_wildcard(value) or bool(WILDCARD_CALLSIGN.match(value))


def _to_int(value):
    """Return value as a non negative integer, or None if it isn't one."""
    text = str(value)
    return int(text) if text.isascii() and text.isdigit() else None


WILDCARD_CALLSIGN = re.compile(r"^[A-Za-z0-9/*?-]{1,14}$")


def _has_wildcard(value):
    return "*" in value or "?" in value


def _like(value):
    """Pattern for LIKE: * is any sequence of characters, ? is one character (issue #48)."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return escaped.replace("*", "%").replace("?", "_")


def _callsign_condition(column, values):
    """SQL condition and parameters for exact callsigns and for callsigns with wildcards."""
    exact = [v for v in values if not _has_wildcard(v)]
    patterns = [_like(v) for v in values if _has_wildcard(v)]
    conditions = []
    if exact:
        conditions.append(column + " IN (" + ",".join("?" * len(exact)) + ")")
    conditions += [column + " LIKE ?" for _ in patterns]
    return "(" + " OR ".join(conditions) + ")", exact + patterns


MAX_TERMS = 5      # words (or alternatives) accepted in each comment filter
MAX_TERM_LEN = 30


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _comment_terms(value):
    """Words of a comment filter: the terms are separated by spaces, the alternatives of a term by |.
    Return a list of lists of words, or None if the filter is not valid."""
    if value is None or value == "":
        return []
    if not isinstance(value, str):
        return None
    terms = [[w for w in term.split("|") if w] for term in value.split()]
    terms = [t for t in terms if t]
    if len(terms) > MAX_TERMS or any(len(t) > MAX_TERMS or any(len(w) > MAX_TERM_LEN for w in t) for t in terms):
        return None
    return terms


def _between(freq):
    return "freq BETWEEN " + str(freq["min"]) + " AND " + str(freq["max"])


def query_build_callsign(logger, callsign):
    """Return (query, params) for the last spots made by and about a callsign."""
    if not _is_callsign(callsign):
        logger.warning("invalid callsign")
        return NO_QUERY

    pattern = _like(callsign) if _has_wildcard(callsign) else callsign
    operator = " LIKE ?" if _has_wildcard(callsign) else " = ?"
    query_string = (
        "(" + SPOT_SELECT + " WHERE spotter" + operator + " ORDER BY rowid desc limit 10)"
        " UNION "
        "(" + SPOT_SELECT + " WHERE spotcall" + operator + " ORDER BY rowid desc limit 10);"
    )
    return query_string, (pattern, pattern)


# Each filter below returns (sql, params) to add to the query, or None if its values are not valid.

def _dxcalls_filter(logger, parameters):
    dxcalls = parameters.get("dxcalls") or []
    if not dxcalls:
        return "", []
    if not isinstance(dxcalls, list) or not all(map(_is_callsign, dxcalls)):
        logger.warning("invalid dx callsign list")
        return None
    condition, values = _callsign_condition("spotcall", dxcalls)
    return " AND " + condition, values


def _adxo_filter(parameters, adxo_calls):
    """Only the stations of the announced DX operations (issue #61)."""
    if not parameters.get("adxo"):
        return "", []
    calls = [c for c in adxo_calls if _is_callsign(c) and not _has_wildcard(c)]
    if not calls:
        return " AND 1 = 0", []
    return " AND spotcall IN (" + ",".join("?" * len(calls)) + ")", calls


def _any_of(conditions):
    return " AND ((" + ") OR (".join(conditions) + "))" if conditions else ""


def _bands_filter(parameters, band_frequencies):
    """Bands: decoding frequencies with json file."""
    return _any_of([
        _between(find_id_json(band_frequencies["bands"], item))
        for item in parameters.get("band") or []
    ]), []


def _modes_filter(parameters, modes_frequencies):
    return _any_of([
        _between(freq)
        for item in parameters.get("mode") or []
        for freq in find_id_json(modes_frequencies["modes"], item)["freq"]
    ]), []


def _exclude_ft_filter(parameters, modes_frequencies):
    """Excluding FT8 or FT4 connections."""
    sql = ""
    for flag, label, mode_id in (("exclft8", "FT8", "digi-ft8"), ("exclft4", "FT4", "digi-ft4")):
        if parameters.get(flag):
            conditions = ["(comment NOT LIKE '%" + label + "%')"]
            conditions += [
                "(freq NOT BETWEEN " + str(freq["min"]) + " AND " + str(freq["max"]) + ")"
                for freq in find_id_json(modes_frequencies["modes"], mode_id)["freq"]
            ]
            sql += " AND (" + " AND ".join(conditions) + ")"
    return sql, []


def _comment_filter(logger, parameters):
    """Text of the comment (issue #26): every term must be there, at least one word of the term;
    none of the excluded words."""
    included = _comment_terms(parameters.get("comm_inc"))
    excluded = _comment_terms(parameters.get("comm_exc"))
    if included is None or excluded is None:
        logger.warning("invalid comment filter")
        return None
    sql = ""
    params = []
    for term in included:
        sql += " AND (" + " OR ".join("comment LIKE ?" for _ in term) + ")"
        params += ["%" + _escape_like(word) + "%" for word in term]
    for word in (w for term in excluded for w in term):
        sql += " AND COALESCE(comment, '') NOT LIKE ?"
        params.append("%" + _escape_like(word) + "%")
    return sql, params


def _continents_filter(parameters, continents_cq):
    """DE and DX continent regions."""
    sql = ""
    for key, column in (("de_re", "spottercq"), ("dx_re", "spotcq")):
        zones = [
            str(find_id_json(continents_cq["continents"], item)["cq"])
            for item in parameters.get(key) or []
        ]
        if zones:
            sql += " AND " + column + " IN (" + ",".join(zones) + ")"
    return sql, []


def _zones_filter(parameters):
    """DE and DX CQ zones."""
    sql = ""
    params = []
    for key, column in (("cqdeInput", "spottercq"), ("cqdxInput", "spotcq")):
        zone = _to_int(parameters.get(key))
        if zone is not None:
            sql += " AND " + column + " = ?"
            params.append(zone)
    return sql, params


def query_build(logger, parameters, band_frequencies, modes_frequencies, continents_cq, adxo_calls=()):
    """Return (query, params) for the spot list, according to the filters."""
    try:
        # Last rowid fetched by front end
        query_string = SPOT_SELECT + " WHERE rowid > ?"
        params = [_to_int(parameters.get("lr")) or 0]

        # the order of the filters is the order of the conditions in the query
        for part in (
            _dxcalls_filter(logger, parameters),
            _adxo_filter(parameters, adxo_calls),
            _bands_filter(parameters, band_frequencies),
            _modes_filter(parameters, modes_frequencies),
            _exclude_ft_filter(parameters, modes_frequencies),
            _comment_filter(logger, parameters),
            _continents_filter(parameters, continents_cq),
            _zones_filter(parameters),
        ):
            if part is None:
                return NO_QUERY
            query_string += part[0]
            params += part[1]

        query_string += " ORDER BY rowid desc limit 50;"
        logger.debug("%s %s", query_string, params)

    except Exception as e:
        logger.error(e)
        return NO_QUERY

    return query_string, tuple(params)


query_build_callsing_list = lambda: 'SELECT spotcall AS dx FROM (select spotcall from spot  order by rowid desc limit 50000) s1  GROUP BY spotcall ORDER BY count(spotcall) DESC, spotcall LIMIT 100;'
