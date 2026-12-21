"""OpenAPI description of the JSON routes (served as /openapi.json and shown in /api.html).

tests/test_routes.py checks that every route described here exists and that no JSON route is missing.
"""
import json

OPENAPI_VERSION = "3.0.3"
ERROR = {"$ref": "#/components/responses/BadRequest"}


def _ids(items):
    return [item["id"] for item in (items or [])]


def build_spec(version, title, server_url, bands=(), modes=(), continents=()):
    """The OpenAPI document. bands, modes and continents are the ids of the configuration of the site."""
    def enum(values):
        return {"enum": list(values)} if values else {}

    time_series = {"type": "object", "description": "Charts data refreshed in the background",
                   "properties": {"last_refresh": {"type": "number", "nullable": True,
                                                   "description": "Unix time of the last refresh of the data"}}}

    def chart(key, description, example, schema):
        body = {"type": "object", "properties": {**time_series["properties"], key: schema}}
        return {"description": description, "content": {"application/json": {"schema": body, "example": example}}}

    no_body_post = {"requestBody": {"required": False, "content": {"application/json": {"schema": {"type": "object"}}}}}

    return {
        "openapi": OPENAPI_VERSION,
        "info": {
            "title": title,
            "version": version,
            "description": ("JSON routes used by the pages of the site. They are public and need no login or token. "
                            "Be gentle: the data of the charts change every few minutes, and a list of spots is "
                            "worth asking for at most once every 30 seconds."),
            "license": {"name": "GPL-3.0", "url": "https://www.gnu.org/licenses/gpl-3.0.html"},
        },
        "servers": [{"url": server_url}],
        "tags": [{"name": "Spots", "description": "The spots of the cluster"},
                 {"name": "Callsigns", "description": "Information on callsigns"},
                 {"name": "Charts", "description": "Data of the charts"},
                 {"name": "Status", "description": "Is the site alive?"}],
        "paths": {
            "/spotlist": {"post": {
                "tags": ["Spots"], "operationId": "spotlist",
                "summary": "Last spots, with filters",
                "description": ("Returns up to 50 spots, the newest first. All the filters are optional and are "
                                "combined with AND. If `callsign` is present the other filters are ignored and the "
                                "last 10 spots made by and the last 10 about the callsign are returned. "
                                "A request that is not valid gets an empty list."),
                "requestBody": {"required": True, "content": {"application/json": {
                    "schema": {"$ref": "#/components/schemas/SpotFilter"},
                    "examples": {
                        "latest": {"summary": "Spots of the 20 and 40 m bands, in CW",
                                   "value": {"lr": 0, "band": ["20", "40"], "mode": ["cw"]}},
                        "wildcard": {"summary": "Italian stations, without FT8 and FT4",
                                     "value": {"dxcalls": ["I*"], "exclft8": True, "exclft4": True}},
                        "comment": {"summary": "Comments with POTA or SOTA, but not QRP",
                                    "value": {"comm_inc": "POTA|SOTA", "comm_exc": "QRP"}},
                        "callsign": {"summary": "Search of a callsign", "value": {"callsign": "IU1BOW"}},
                    }}}},
                "responses": {
                    "200": {"description": "List of spots (it can be empty)",
                            "content": {"application/json": {"schema": {"type": "array", "items": {"$ref": "#/components/schemas/Spot"}}}}},
                    "400": ERROR},
            }},
            "/ping": {"get": {
                "tags": ["Status"], "operationId": "ping",
                "summary": "Is the site alive?",
                "description": ("Answers `ok` as long as the site is running. It does not use the database, so it "
                                "is cheap and can be asked often (for example by a monitor every minute). "
                                "It says nothing on the data: the answer is never kept in a cache."),
                "responses": {
                    "200": {"description": "The site is running",
                            "content": {"application/json": {
                                "schema": {"type": "object", "properties": {"status": {"type": "string", "enum": ["ok"]}}},
                                "example": {"status": "ok"}}}}},
            }},
            "/status": {"get": {
                "tags": ["Status"], "operationId": "status",
                "summary": "Can the site reach its database?",
                "description": ("Says if the database of the cluster answers. The answer is kept for a few seconds, "
                                "so it can be asked often; the menu bar of the site asks it every 30 seconds."),
                "responses": {
                    "200": {"description": "State of the database",
                            "content": {"application/json": {
                                "schema": {"type": "object", "properties": {
                                    "database": {"type": "string", "enum": ["connected", "disconnected"]}}},
                                "example": {"database": "connected"}}}}},
            }},
            "/callsign": {"get": {
                "tags": ["Callsigns"], "operationId": "callsign",
                "summary": "Country of a callsign",
                "description": ("Finds the country of a callsign with the longest matching prefix of the cty table. "
                                "A callsign that is not found gets `unknown country`."),
                "parameters": [{"name": "c", "in": "query", "required": True, "description": "Callsign",
                                "schema": {"type": "string", "maxLength": 30}, "example": "IU1BOW"}],
                "responses": {
                    "200": {"description": "Data of the prefix",
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Prefix"}}}},
                    "400": ERROR},
            }},
            "/plot_get_heatmap_data": {"post": {
                "tags": ["Charts"], "operationId": "heatmap",
                "summary": "Activity of the bands from a continent (last hour)",
                "requestBody": {"required": True, "content": {"application/json": {
                    "schema": {"type": "object", "required": ["continent"],
                               "properties": {"continent": {"type": "string", "description": "Id of a continent of the site", **enum(continents)}}},
                    "example": {"continent": (list(continents) or ["EU"])[0]}}}},
                "responses": {
                    "200": chart("band activity", "Triples of continent index, band index and number of spots; "
                                 "the indexes follow the order of continents and bands of the configuration",
                                 {"last_refresh": 1767225600.5, "band activity": [[0, 5, 12], [0, 6, 3]]},
                                 {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}}),
                    "400": ERROR},
            }},
            "/plot_get_dx_spots_per_month": {"post": {
                "tags": ["Charts"], "operationId": "spotsPerMonth", "summary": "DX spots per month, last 3 years",
                **no_body_post,
                "responses": {"200": chart("spots_per_month", "Number of spots of each month of the year, for 3 years",
                                           {"last_refresh": 1767225600.5, "spots_per_month": {"1": {"year_0": 1000, "year_1": 900, "year_2": 800}}},
                                           {"type": "object", "additionalProperties": {"type": "object", "additionalProperties": {"type": "integer"}}}),
                              "204": {"description": "No data"}}}},
            "/plot_get_dx_spots_trend": {"post": {
                "tags": ["Charts"], "operationId": "spotsTrend", "summary": "Trend of the spots per day (last 5 years)",
                **no_body_post,
                "responses": {"200": chart("spots_trend", "Spots per day, smoothed with a 30-day moving average, by date",
                                           {"last_refresh": 1767225600.5, "spots_trend": {"2026-01-01": 4200.0}},
                                           {"type": "object", "additionalProperties": {"type": "number"}}),
                              "204": {"description": "No data"}}}},
            "/plot_get_hour_band": {"post": {
                "tags": ["Charts"], "operationId": "hourBand", "summary": "Spots by band and hour of the day (last month)",
                **no_body_post,
                "responses": {"200": chart("hour_band", "For each band (`other` for the frequencies out of the bands), the spots of each hour of the day (0-23, UTC of the server)",
                                           {"last_refresh": 1767225600.5, "hour_band": {"20": {"14": 310, "15": 120}}},
                                           {"type": "object", "additionalProperties": {"type": "object", "additionalProperties": {"type": "integer"}}}),
                              "204": {"description": "No data"}}}},
            "/plot_get_world_dx_spots_live": {"post": {
                "tags": ["Charts"], "operationId": "worldLive", "summary": "Where the DX of the last hour are",
                **no_body_post,
                "responses": {"200": chart("world_dx_spots_live", "Position of the DX spotted in the last hour",
                                           {"last_refresh": 1767225600.5, "world_dx_spots_live": [{"lat": 41.9, "lon": -12.5, "count": 3}]},
                                           {"type": "array", "items": {"type": "object", "properties": {
                                               "lat": {"type": "number"}, "lon": {"type": "number"}, "count": {"type": "number"}}}}),
                              "204": {"description": "No data"}}}},
        },
        "components": {
            "responses": {"BadRequest": {"description": "Missing or wrong parameter",
                                         "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}}},
            "schemas": {
                "Error": {"type": "object", "properties": {"error": {"type": "string"}}, "example": {"error": "A continent is required"}},
                "SpotFilter": {"type": "object", "properties": {
                    "lr": {"type": "integer", "minimum": 0, "default": 0,
                           "description": "Last row received: only newer spots are returned"},
                    "callsign": {"type": "string", "maxLength": 14,
                                 "description": "Search by callsign (also `*` and `?`). Ignores the other filters"},
                    "dxcalls": {"type": "array", "items": {"type": "string", "maxLength": 14},
                                "description": "DX callsigns; `*` and `?` are wildcards"},
                    "band": {"type": "array", "items": {"type": "string", **enum(bands)}, "description": "Bands"},
                    "mode": {"type": "array", "items": {"type": "string", **enum(modes)}, "description": "Modes, by frequency"},
                    "exclft8": {"type": "boolean", "description": "Hide the FT8 spots"},
                    "exclft4": {"type": "boolean", "description": "Hide the FT4 spots"},
                    "adxo": {"type": "boolean", "description": "Only the stations of the announced DX operations"},
                    "comm_inc": {"type": "string", "maxLength": 150,
                                 "description": "Words that the comment must contain: space between words = all of them, `A|B` = one of them"},
                    "comm_exc": {"type": "string", "maxLength": 150, "description": "Words that the comment must not contain"},
                    "de_re": {"type": "array", "items": {"type": "string", **enum(continents)}, "description": "Continents of the spotter"},
                    "dx_re": {"type": "array", "items": {"type": "string", **enum(continents)}, "description": "Continents of the DX"},
                    "cqdeInput": {"type": "integer", "minimum": 1, "maximum": 40, "description": "CQ zone of the spotter"},
                    "cqdxInput": {"type": "integer", "minimum": 1, "maximum": 40, "description": "CQ zone of the DX"},
                }},
                "Spot": {"type": "object", "properties": {
                    "rowid": {"type": "integer"},
                    "de": {"type": "string", "description": "Spotter"},
                    "dx": {"type": "string", "description": "Station spotted"},
                    "freq": {"type": "number", "description": "kHz"},
                    "comm": {"type": "string", "nullable": True, "description": "Comment"},
                    "time": {"type": "integer", "description": "Unix time"},
                    "spotdxcc": {"type": "integer", "nullable": True},
                    "country": {"type": "string", "description": "Country of the DX"},
                    "iso": {"type": "string", "description": "ISO code of the country (`xx` if unknown)"},
                    "mode": {"type": "string", "description": "CW, SSB, FM, FT8, FT4, DIGI, PSK, RTTY, JS8, WSPR, SSTV or empty"},
                }, "example": {"rowid": 123456, "de": "IK1XYZ", "dx": "JA1ABC", "freq": 14025.0, "comm": "CW 599",
                               "time": 1767225600, "spotdxcc": 339, "country": "Japan", "iso": "jp", "mode": "CW"}},
                "Prefix": {"type": "object", "properties": {
                    "country": {"type": "string"}, "iso": {"type": "string"}, "match": {"type": "string", "description": "Prefix found"},
                    "continent": {"type": "string"}, "wpx": {"type": "string", "description": "WPX prefix"},
                    "cq": {"type": "string"}, "itu": {"type": "string"}, "lat": {"type": "string"}, "lon": {"type": "string"},
                }, "description": "Other fields of the cty table can be present",
                    "example": {"country": "Italy", "iso": "it", "match": "IU1", "continent": "EU", "cq": "15", "itu": "28", "lat": "45.07", "lon": "-7.67"}},
            },
        },
    }


def operations(spec):
    """The operations of the spec as simple data, to show them in a page."""
    result = []
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            body = (op.get("requestBody") or {}).get("content", {}).get("application/json", {})
            examples = [{"title": e.get("summary", ""), "json": json.dumps(e["value"])}
                        for e in (body.get("examples") or {}).values()]
            if not examples and "example" in body:
                examples = [{"title": "", "json": json.dumps(body["example"])}]
            query = [{"name": p["name"], "type": p["schema"].get("type", ""), "required": p.get("required", False),
                      "description": p.get("description", "")} for p in op.get("parameters", [])]
            result.append({
                "method": method.upper(), "path": path, "id": op["operationId"], "tag": op["tags"][0],
                "summary": op["summary"], "description": op.get("description", ""),
                "query": query, "fields": _fields(spec, body.get("schema")),
                "examples": examples, "post": method == "post",
                "responses": [{"status": code, "description": r.get("description", r.get("$ref", "").rsplit("/", 1)[-1])}
                              for code, r in op["responses"].items()],
            })
    return result


def _fields(spec, schema):
    if not schema:
        return []
    if "$ref" in schema:
        schema = spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
    required = set(schema.get("required", []))
    fields = []
    for name, prop in schema.get("properties", {}).items():
        kind = prop.get("type", "")
        if kind == "array":
            kind = "array of " + prop.get("items", {}).get("type", "")
        fields.append({"name": name, "type": kind, "required": name in required, "description": prop.get("description", "")})
    return fields
