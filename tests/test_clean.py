import copy
import json

import pytest

from conftest import leaves
from n8n_workflow_clean.clean import STEPS, clean


def steps_of(changes):
    return {c.step for c in changes}


def test_example_is_fully_cleaned(wf):
    new, changes = clean(wf)
    assert steps_of(changes) == set(STEPS)
    for gone in ("pinData", "staticData", "id", "versionId"):
        assert gone not in new
    assert "instanceId" not in new["meta"] and new["meta"]["templateCredsSetupCompleted"] is True
    assert new["active"] is False
    assert "webhookId" not in new["nodes"][0]
    assert new["nodes"][2]["credentials"]["slackApi"] == {"name": "Sales Slack"}
    hdr = new["nodes"][1]["parameters"]["headerParameters"]["parameters"]
    assert hdr[0]["value"] == "Bearer REPLACE_ME" and hdr[1]["value"] == "application/json"


def test_input_is_not_modified(wf):
    before = copy.deepcopy(wf)
    clean(wf)
    assert wf == before


def test_idempotent(wf):
    once, _ = clean(wf)
    twice, changes = clean(once)
    assert twice == once and changes == []


def test_idempotent_with_custom_placeholder(wf):
    once, _ = clean(wf, placeholder="<hidden-value>")
    twice, changes = clean(once, placeholder="<hidden-value>")
    assert twice == once and changes == []


def test_connections_nodes_and_parameters_survive(wf):
    new, _ = clean(wf)
    assert new["connections"] == wf["connections"]
    assert [(n["name"], n["type"], n["position"]) for n in new["nodes"]] == [(n["name"], n["type"], n["position"]) for n in wf["nodes"]]
    assert new["nodes"][0]["parameters"] == wf["nodes"][0]["parameters"]
    assert new["nodes"][2]["parameters"]["text"] == "={{ $json.name }} just signed up"


def test_every_change_is_reported(wf):
    """Leaves that differ between input and output must all be covered by the change report."""
    new, changes = clean(wf)
    old_leaves, new_leaves = dict(leaves(wf)), dict(leaves(new))
    touched = {p for p in set(old_leaves) | set(new_leaves) if old_leaves.get(p, object()) != new_leaves.get(p, object())}
    assert touched

    def reported(p):
        norm = p
        for n in wf["nodes"]:
            norm = norm.replace(f"nodes[{wf['nodes'].index(n)}]", f"nodes[{n['name']}]")
        return any(norm == c.path or norm.startswith(c.path + ".") or norm.startswith(c.path + "[") or c.path.startswith(norm) for c in changes)

    assert all(reported(p) for p in touched), [p for p in touched if not reported(p)]


@pytest.mark.parametrize("step", STEPS)
def test_skip_each_step(wf, step):
    _, changes = clean(wf, skip={step})
    assert step not in steps_of(changes)
    assert steps_of(changes) == set(STEPS) - {step}


def test_skip_pin_data_keeps_it(wf):
    new, _ = clean(wf, skip={"pin-data"})
    assert new["pinData"] == wf["pinData"]


def test_active_false_is_untouched(wf):
    wf["active"] = False
    _, changes = clean(wf)
    assert "active" not in steps_of(changes)


def test_meta_removed_when_empty(wf):
    wf["meta"] = {"instanceId": "abc"}
    new, _ = clean(wf)
    assert "meta" not in new


def node(params):
    return {"nodes": [{"name": "N", "type": "x", "parameters": params}], "connections": {}}


@pytest.mark.parametrize(
    "value",
    [
        "sk-" + "a1B2c3D4" * 5,
        "ghp_" + "a1B2c3D4e5" * 4,
        "AKIA" + "ABCDEFGHIJKLMNOP",
        "xoxb-1234567890-abcdefghij",
        "SG." + "abcdefgh12345678" + "." + "abcdefgh12345678",
        "-----BEGIN " + "PRIVATE KEY-----",
    ],
)
def test_token_shapes_inside_text_are_replaced(value):
    new, changes = clean(node({"body": f"key is {value} ok"}))
    assert value not in json.dumps(new)
    assert new["nodes"][0]["parameters"]["body"] == "key is REPLACE_ME ok"
    assert changes[0].step == "secrets" and value not in changes[0].detail


def test_direct_secret_fields(wf):
    new, changes = clean(node({"apiKey": "a1b2c3d4e5f6a7b8", "password": "hunter2hunter2", "token": "short"}))
    p = new["nodes"][0]["parameters"]
    assert p["apiKey"] == "REPLACE_ME" and p["password"] == "REPLACE_ME"
    assert p["token"] == "short"  # too short to be plausible, left alone
    assert len(changes) == 2


def test_expressions_and_placeholders_are_left_alone():
    params = {"apiKey": "={{ $env.API_KEY }}", "password": "YOUR_PASSWORD_HERE", "token": "<token>", "url": "={{ $json.base }}/v1"}
    new, changes = clean(node(params))
    assert new["nodes"][0]["parameters"] == params and changes == []


def test_expression_containing_literal_token_is_redacted():
    tok = "ghp_" + "a1B2c3D4e5" * 4
    new, changes = clean(node({"x": "={{ 'Bearer " + tok + "' }}"}))
    assert tok not in json.dumps(new) and changes


def test_header_pairs_and_query_pairs():
    params = {"queryParameters": {"parameters": [{"name": "api_key", "value": "9f8e7d6c5b4a3921"}, {"name": "page", "value": "2"}]},
              "headerParameters": {"parameters": [{"name": "X-API-Key", "value": "9f8e7d6c5b4a3921"}, {"name": "Authorization", "value": "Basic dXNlcjpwYXNzd29yZDEyMzQ="}]}}
    new, _ = clean(node(params))
    q = new["nodes"][0]["parameters"]["queryParameters"]["parameters"]
    h = new["nodes"][0]["parameters"]["headerParameters"]["parameters"]
    assert q[0]["value"] == "REPLACE_ME" and q[1]["value"] == "2"
    assert h[0]["value"] == "REPLACE_ME" and h[1]["value"] == "Basic REPLACE_ME"


def test_url_password_replaced_user_kept():
    new, _ = clean(node({"url": "postgres://admin:s3cr3tpassw0rd@db.internal:5432/app"}))
    assert new["nodes"][0]["parameters"]["url"] == "postgres://admin:REPLACE_ME@db.internal:5432/app"


def test_malformed_shapes_do_not_crash():
    for wf in ({"nodes": "x"}, {"nodes": [1, None, "a", {"parameters": 5}]}, {"nodes": [{"credentials": {"a": 5, "b": {"name": "n"}}}], "pinData": [], "meta": 3}):
        clean(wf)


def test_pin_data_report_counts(wf):
    _, changes = clean(wf)
    pin = next(c for c in changes if c.step == "pin-data")
    assert "1 pinned item(s) on 1 node(s)" == pin.detail


@pytest.mark.parametrize(
    "text,expected",
    [
        ("https://api.example.com/v1/items?apikey=a1b2c3d4e5f6g7h8&page=2", "https://api.example.com/v1/items?apikey=REPLACE_ME&page=2"),
        ("const API_KEY = 'a1b2c3d4e5f6g7h8';", "const API_KEY = 'REPLACE_ME';"),
        ('{"token": "a1b2c3d4e5f6g7h8"}', '{"token": "REPLACE_ME"}'),
        ("https://x.example/cb?access_token=9f8e7d6c5b4a&state=1", "https://x.example/cb?access_token=REPLACE_ME&state=1"),
    ],
)
def test_assignments_in_urls_and_code(text, expected):
    new, changes = clean(node({"jsCode": text}))
    assert new["nodes"][0]["parameters"]["jsCode"] == expected
    assert changes and "a1b2c3d4" not in changes[0].detail


@pytest.mark.parametrize(
    "text",
    [
        "token=abcdefghijklmnop",  # no digit
        "password: 1234567890123",  # no letter
        "apikey=$json.key_value_1",  # expression-like
        "secret: YOUR_SECRET_VALUE_1",  # placeholder
        "the token is short",
        "token=a1b2",  # too short
        "apikey={{ $env.KEY_A1 }}",
    ],
)
def test_assignment_false_positives_left_alone(text):
    new, changes = clean(node({"jsCode": text}))
    assert new["nodes"][0]["parameters"]["jsCode"] == text and not changes


def test_literal_key_inside_an_expression_url_is_redacted():
    text = "=https://api.example.com/q?symbol={{ $json.s }}&apikey=a1b2c3d4e5f6g7h8"
    new, changes = clean(node({"url": text}))
    assert new["nodes"][0]["parameters"]["url"] == "=https://api.example.com/q?symbol={{ $json.s }}&apikey=REPLACE_ME"
    assert changes
