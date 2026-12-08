# Query builders for the spot table.
# Every value coming from the client MUST be passed as a bound parameter ("?"),
# never concatenated. Only values read from the local json files are inlined.

MAX_CALLSIGN_LEN = 14  # size of spotter / spotcall columns

SPOT_SELECT = (
    "SELECT rowid, spotter AS de, freq, spotcall AS dx, comment AS comm, time, spotdxcc from spot"
)

NO_QUERY = ("", ())


# find id  in json : ie frequency / continent
def find_id_json(json_object, name):
    return [obj for obj in json_object if obj["id"] == name][0]


def _is_callsign(value):
    return isinstance(value, str) and 0 < len(value) <= MAX_CALLSIGN_LEN


def _to_int(value):
    """Return value as a non negative integer, or None if it isn't one."""
    text = str(value)
    return int(text) if text.isascii() and text.isdigit() else None


def _between(freq):
    return "freq BETWEEN " + str(freq["min"]) + " AND " + str(freq["max"])


def query_build_callsign(logger, callsign):
    """Return (query, params) for the last spots made by and about a callsign."""
    if not _is_callsign(callsign):
        logger.warning("invalid callsign")
        return NO_QUERY

    query_string = (
        "(" + SPOT_SELECT + " WHERE spotter = ? ORDER BY rowid desc limit 10)"
        " UNION "
        "(" + SPOT_SELECT + " WHERE spotcall = ? ORDER BY rowid desc limit 10);"
    )
    return query_string, (callsign, callsign)


def query_build(logger, parameters, band_frequencies, modes_frequencies, continents_cq):
    """Return (query, params) for the spot list, according to the filters."""
    try:
        # Last rowid fetched by front end
        last_rowid = _to_int(parameters["lr"]) or 0

        query_string = SPOT_SELECT + " WHERE rowid > ?"
        params = [last_rowid]

        # spot dx callsigns
        dxcalls = parameters.get("dxcalls") or []
        if dxcalls:
            if not isinstance(dxcalls, list) or not all(map(_is_callsign, dxcalls)):
                logger.warning("invalid dx callsign list")
                return NO_QUERY
            query_string += " AND spotcall IN (" + ",".join("?" * len(dxcalls)) + ")"
            params += dxcalls

        # bands: decoding frequencies with json file
        bands = [
            _between(find_id_json(band_frequencies["bands"], item))
            for item in parameters.get("band") or []
        ]
        if bands:
            query_string += " AND ((" + ") OR (".join(bands) + "))"

        # modes
        modes = [
            _between(freq)
            for item in parameters.get("mode") or []
            for freq in find_id_json(modes_frequencies["modes"], item)["freq"]
        ]
        if modes:
            query_string += " AND ((" + ") OR (".join(modes) + "))"

        # excluding FT8 or FT4 connections
        for flag, label, mode_id in (("exclft8", "FT8", "digi-ft8"), ("exclft4", "FT4", "digi-ft4")):
            if parameters.get(flag):
                conditions = ["(comment NOT LIKE '%" + label + "%')"]
                conditions += [
                    "(freq NOT BETWEEN " + str(freq["min"]) + " AND " + str(freq["max"]) + ")"
                    for freq in find_id_json(modes_frequencies["modes"], mode_id)["freq"]
                ]
                query_string += " AND (" + " AND ".join(conditions) + ")"

        # DE and DX continent regions
        for key, column in (("de_re", "spottercq"), ("dx_re", "spotcq")):
            zones = [
                str(find_id_json(continents_cq["continents"], item)["cq"])
                for item in parameters.get(key) or []
            ]
            if zones:
                query_string += " AND " + column + " IN (" + ",".join(zones) + ")"

        # DE and DX CQ zones
        for key, column in (("cqdeInput", "spottercq"), ("cqdxInput", "spotcq")):
            zone = _to_int(parameters.get(key))
            if zone is not None:
                query_string += " AND " + column + " = ?"
                params.append(zone)

        query_string += " ORDER BY rowid desc limit 50;"
        logger.debug("%s %s", query_string, params)

    except Exception as e:
        logger.error(e)
        return NO_QUERY

    return query_string, tuple(params)


query_build_callsing_list = lambda: 'SELECT spotcall AS dx FROM (select spotcall from spot  order by rowid desc limit 50000) s1  GROUP BY spotcall ORDER BY count(spotcall) DESC, spotcall LIMIT 100;'
