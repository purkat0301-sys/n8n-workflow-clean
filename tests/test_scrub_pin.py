import json

from n8n_workflow_clean.clean import clean
from n8n_workflow_clean.cli import main


def wf_with_pin(pin):
    return {"name": "t", "nodes": [{"name": "A", "type": "n8n-nodes-base.set", "parameters": {}}], "connections": {}, "pinData": pin}


PIN = {"Fetch": [
    {"json": {"email": "Jane.Doe@mail.invalid", "cc": "ops@example.com", "phone": "+7 (701) 555-12-34",
              "mobileNumber": 87015551234, "id": 1234567890, "amount": 1999.5, "date": "2026-11-30",
              "note": "call +44 20 7946 0958 or write to jane.doe@mail.invalid",
              "apiKey": "q8Zr2LmN0pX7vB4c", "auth": "Bearer abcdefghij0123456789xyz",
              "token_text": "key ghp_" + "a" * 36}},
    {"json": {"email": "jane.doe@mail.invalid", "phone": "+7 701 555 12 34", "zip": "050000", "ok": True, "none": None}},
]}


def scrubbed():
    new, changes = clean(wf_with_pin(json.loads(json.dumps(PIN))), scrub_pin_data=True)
    return new, changes


def test_pin_data_is_kept_and_personal_data_masked():
    new, changes = scrubbed()
    a, b = new["pinData"]["Fetch"][0]["json"], new["pinData"]["Fetch"][1]["json"]
    assert a["email"] == "email-1@example.com" and b["email"] == "email-1@example.com"  # same address, same number
    assert a["cc"] == "ops@example.com"
    assert a["phone"] == "PHONE-1" and b["phone"] == "PHONE-1"  # same digits, same number
    assert a["mobileNumber"] == "PHONE-2"
    assert a["note"] == "call PHONE-3 or write to email-1@example.com"
    assert a["apiKey"] == "REPLACE_ME" and a["auth"] == "Bearer REPLACE_ME" and "ghp_" not in a["token_text"]
    pin_changes = [c for c in changes if c.step == "pin-data"]
    assert len(pin_changes) == 1 and pin_changes[0].detail.startswith("kept; masked")
    assert "emails: 3" in pin_changes[0].detail and "phone numbers: 4" in pin_changes[0].detail


def test_ids_amounts_dates_and_flags_are_untouched():
    new, _ = scrubbed()
    a, b = new["pinData"]["Fetch"][0]["json"], new["pinData"]["Fetch"][1]["json"]
    assert a["id"] == 1234567890 and a["amount"] == 1999.5 and a["date"] == "2026-11-30"
    assert b["zip"] == "050000" and b["ok"] is True and b["none"] is None


def test_scrub_is_idempotent_and_input_not_modified():
    original = wf_with_pin(json.loads(json.dumps(PIN)))
    snapshot = json.dumps(original, sort_keys=True)
    new, _ = clean(original, scrub_pin_data=True)
    assert json.dumps(original, sort_keys=True) == snapshot
    again, changes = clean(new, scrub_pin_data=True)
    assert again == new and changes == []


def test_default_still_removes_pin_data():
    new, changes = clean(wf_with_pin(PIN))
    assert "pinData" not in new and changes[0].step == "pin-data"


def test_clean_pin_data_reports_no_change():
    new, changes = clean(wf_with_pin({"A": [{"json": {"n": 1, "who": "a@example.org"}}]}), scrub_pin_data=True)
    assert changes == [] and new["pinData"] == {"A": [{"json": {"n": 1, "who": "a@example.org"}}]}


def test_cli_flag_and_conflict_with_skip(tmp_path, capsys):
    f = tmp_path / "w.json"
    f.write_text(json.dumps(wf_with_pin(PIN)), encoding="utf-8")
    assert main([str(f), "--scrub-pin-data", "--skip", "pin-data"]) == 2
    assert "needs the pin-data step" in capsys.readouterr().err
    assert main([str(f), "--scrub-pin-data", "--write", "-q"]) == 0
    out = json.loads(f.read_text(encoding="utf-8"))
    assert out["pinData"]["Fetch"][0]["json"]["email"] == "email-1@example.com"
    assert "mail.invalid" not in f.read_text(encoding="utf-8")
    assert main([str(f), "--scrub-pin-data", "--check"]) == 0


def test_secretish_keys_in_pin_data_are_masked_only_when_random_looking():
    pin = {"A": [{"json": {"sessionKey": "a8f3k29dk3ls0q1z", "cart_token": "Zx9" * 9, "passwordHash": "$2b$10$abcdefgh1234",
                            "primaryKey": "id", "sortKey": "created at", "keyName": "a8f3k29dk3ls0q1z", "monkey": "bananas123"}}]}
    new, _ = clean(wf_with_pin(pin), scrub_pin_data=True)
    j = new["pinData"]["A"][0]["json"]
    assert j["sessionKey"] == j["cart_token"] == "REPLACE_ME"
    assert j["primaryKey"] == "id" and j["sortKey"] == "created at" and j["keyName"] == "a8f3k29dk3ls0q1z"
    assert j["monkey"] == "bananas123"
