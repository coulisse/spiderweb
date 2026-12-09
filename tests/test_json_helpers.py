import json

from lib.web import helpers as webapp


def test_json_response_has_json_type_and_keeps_key_order():
    response = webapp.json_response({"b": 1, "a": 2})
    assert response.mimetype == "application/json"
    assert list(json.loads(response.get_data()).keys()) == ["b", "a"]


def test_json_or_204():
    assert webapp.json_or_204(None).status_code == 204
    assert webapp.json_or_204([]).status_code == 204
    assert webapp.json_or_204({}).status_code == 204
    assert webapp.json_or_204({"a": 1}).status_code == 200


def test_json_error():
    response = webapp.json_error("bad", 400)
    assert response.status_code == 400 and json.loads(response.get_data()) == {"error": "bad"}
