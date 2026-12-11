"""Stateless API keys for the hosted /mcp endpoint."""
import json
import time

import pytest

from app import api_keys

MCP_HEADERS = {"accept": "application/json, text/event-stream", "content-type": "application/json"}


def mcp_call(client, tool, args, key=None):
    headers = dict(MCP_HEADERS)
    if key:
        headers["authorization"] = f"Bearer {key}"
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}}
    return client.post("/mcp/", headers=headers, json=body)


def tool_json(r):
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    return res.get("structuredContent") or json.loads(res["content"][0]["text"])


def test_issue_and_verify_roundtrip():
    k = api_keys.issue("laptop", "garcia-family", 30)
    assert k["key"].startswith("ff_") and k["household"] == "garcia-family"
    claims = api_keys.verify(k["key"])
    assert claims["hh"] == "garcia-family" and claims["lbl"] == "laptop"
    assert claims["exp"] - claims["iat"] == 30 * 86400


def test_tampered_key_is_refused():
    k = api_keys.issue("x", "me")["key"]
    payload, sig = k[3:].rsplit(".", 1)
    forged = api_keys._b64(json.dumps({"kid": "x", "iat": 1, "hh": "someone-else"}).encode())
    with pytest.raises(api_keys.InvalidKey):
        api_keys.verify(f"ff_{forged}.{sig}")
    with pytest.raises(api_keys.InvalidKey):
        api_keys.verify("ff_nonsense")
    with pytest.raises(api_keys.InvalidKey):
        api_keys.verify("sk-not-ours")


def test_expired_key_is_refused(monkeypatch):
    k = api_keys.issue("old", None, 1)["key"]
    monkeypatch.setattr(time, "time", lambda: 10**11)
    with pytest.raises(api_keys.InvalidKey, match="expired"):
        api_keys.verify(k)


def test_rotating_the_secret_revokes_keys(monkeypatch):
    k = api_keys.issue("a")["key"]
    monkeypatch.setenv("FOODFORGE_KEY_SECRET", "a-new-secret")
    api_keys.reset()
    try:
        with pytest.raises(api_keys.InvalidKey):
            api_keys.verify(k)
    finally:
        monkeypatch.delenv("FOODFORGE_KEY_SECRET")
        api_keys.reset()


def test_bad_household_is_rejected(client):
    assert client.post("/api/keys", json={"household": "../etc"}).status_code == 422


def test_key_endpoints(client):
    info = client.get("/api/keys/info").json()
    assert info["required"] is False and info["stable"] is True
    k = client.post("/api/keys", json={"label": "Cursor", "household": "Key-Test", "days": 7}).json()
    assert k["household"] == "key-test" and k["expires_at"]
    ok = client.get("/api/keys/verify", headers={"authorization": f"Bearer {k['key']}"})
    assert ok.status_code == 200 and ok.json()["valid"] and ok.json()["label"] == "Cursor"
    assert client.get("/api/keys/verify", headers={"x-api-key": k["key"]}).status_code == 200
    assert client.get("/api/keys/verify", headers={"authorization": "Bearer ff_bad.key"}).status_code == 401
    assert client.get("/api/keys/verify").status_code == 401


def test_mcp_open_without_key(client):
    out = tool_json(mcp_call(client, "whats_in", {"food": "pesto"}))
    assert "tree_nut" in json.dumps(out)


def test_mcp_refuses_invalid_key(client):
    r = mcp_call(client, "graph_overview", {}, key="ff_abc.def")
    assert r.status_code == 401 and r.json()["error"] == "invalid_api_key"


def test_mcp_key_selects_household(client):
    k = client.post("/api/keys", json={"label": "agent", "household": "key-house"}).json()["key"]
    tool_json(mcp_call(client, "update_household_profile", {"allergens": ["sesame"]}, key=k))
    prof = tool_json(mcp_call(client, "household_profile", {}, key=k))
    assert prof["id"] == "person:key-house" and prof["allergens"] == ["sesame"]
    # without the key, the default household is untouched
    assert "sesame" not in tool_json(mcp_call(client, "household_profile", {}))["allergens"]
    # an explicit household argument still wins over the key's
    assert tool_json(mcp_call(client, "household_profile", {"household": "other-house"}, key=k))["id"] == "person:other-house"


def test_mcp_requires_key_when_configured(client, monkeypatch):
    monkeypatch.setenv("FOODFORGE_REQUIRE_KEY", "1")
    assert mcp_call(client, "graph_overview", {}).status_code == 401
    k = client.post("/api/keys", json={"label": "ci"}).json()["key"]
    assert tool_json(mcp_call(client, "graph_overview", {}, key=k))
