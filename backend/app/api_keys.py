"""Stateless API keys for the hosted MCP endpoint.

A key is a signed token, not a database row:

    ff_<payload>.<signature>

``payload`` is base64url JSON (key id, label, household, issued-at, expiry) and ``signature`` is an
HMAC-SHA256 of it under a server secret. Any instance that knows the secret can check a key without
looking anything up, which is what a serverless host like Vercel needs: its filesystem is read-only
except /tmp, and /tmp disappears when an instance is recycled, so a key table there would forget keys.

The secret comes from ``FOODFORGE_KEY_SECRET``. Without it, a local install generates one and keeps it
in ``backend/data/.key_secret`` so keys survive restarts. On an ephemeral host with no secret set, a
random secret is made per instance and keys stop working when the instance changes; ``/api/keys/info``
reports that as ``stable: false`` and the web app says so.

Limitations, stated plainly: keys can't be revoked one by one (there is no table to delete them from).
They expire (default 365 days), and rotating ``FOODFORGE_KEY_SECRET`` revokes every key at once.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from contextvars import ContextVar
from pathlib import Path

PREFIX = "ff_"
MAX_DAYS = 3650
_SECRET_FILE = Path(__file__).resolve().parents[1] / "data" / ".key_secret"
_secret: bytes | None = None
_stable = True

# The household a valid key was issued for. MCP tools use it when the caller doesn't name one.
KEY_HOUSEHOLD: ContextVar[str | None] = ContextVar("ff_key_household", default=None)


class InvalidKey(Exception):
    pass


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _load_secret() -> bytes:
    global _secret, _stable
    if _secret is not None:
        return _secret
    env = os.getenv("FOODFORGE_KEY_SECRET", "").strip()
    if env:
        _secret, _stable = env.encode(), True
    elif os.getenv("FOODFORGE_EPHEMERAL") == "1":
        _secret, _stable = secrets.token_bytes(32), False
    else:
        try:
            if _SECRET_FILE.exists():
                _secret = _SECRET_FILE.read_bytes().strip()
            else:
                _SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
                _secret = secrets.token_hex(32).encode()
                _SECRET_FILE.write_bytes(_secret)
                os.chmod(_SECRET_FILE, 0o600)
            _stable = True
        except OSError:  # read-only disk: keys work until this process exits
            _secret, _stable = secrets.token_bytes(32), False
    return _secret


def reset() -> None:
    """Forget the cached secret (tests, or after rotating FOODFORGE_KEY_SECRET)."""
    global _secret
    _secret = None


def required() -> bool:
    return os.getenv("FOODFORGE_REQUIRE_KEY", "").lower() in ("1", "true", "yes")


def info() -> dict:
    _load_secret()
    return {"required": required(), "stable": _stable, "scheme": "Authorization: Bearer <key>",
            "revocable": "rotate FOODFORGE_KEY_SECRET to revoke all keys", "max_days": MAX_DAYS}


def _sign(payload: str) -> str:
    return _b64(hmac.new(_load_secret(), payload.encode(), hashlib.sha256).digest())


def _clean_household(h: str | None) -> str | None:
    h = (h or "").strip().lower()
    if not h:
        return None
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", h):
        raise ValueError("household must be 1-64 characters: lowercase letters, digits, '-' or '_'")
    return h


def issue(label: str = "", household: str | None = None, days: int | None = 365) -> dict:
    label = (label or "").strip()[:60]
    now = int(time.time())
    claims = {"kid": secrets.token_hex(6), "lbl": label, "iat": now}
    hh = _clean_household(household)
    if hh:
        claims["hh"] = hh
    if days:
        claims["exp"] = now + max(1, min(int(days), MAX_DAYS)) * 86400
    payload = _b64(json.dumps(claims, separators=(",", ":")).encode())
    key = f"{PREFIX}{payload}.{_sign(payload)}"
    return {"key": key, **describe(claims)}


def describe(claims: dict) -> dict:
    return {"id": claims["kid"], "label": claims.get("lbl", ""), "household": claims.get("hh"),
            "issued_at": claims["iat"], "expires_at": claims.get("exp")}


def verify(key: str) -> dict:
    key = (key or "").strip()
    if not key.startswith(PREFIX) or "." not in key:
        raise InvalidKey("Not a FoodForge API key (it should start with ff_).")
    payload, sig = key[len(PREFIX):].rsplit(".", 1)
    if not hmac.compare_digest(sig, _sign(payload)):
        raise InvalidKey("This API key was not issued by this server, or it was revoked.")
    try:
        claims = json.loads(_unb64(payload))
    except ValueError as e:
        raise InvalidKey("Malformed API key.") from e
    if claims.get("exp") and claims["exp"] < time.time():
        raise InvalidKey("This API key has expired. Generate a new one.")
    return claims


def key_from_headers(headers: dict[str, str]) -> str | None:
    auth = headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return headers.get("x-api-key") or None


class MCPKeyMiddleware:
    """ASGI wrapper for the /mcp app: checks the key, and remembers its household for the tools.

    No key: allowed unless FOODFORGE_REQUIRE_KEY is set. A key that is present but invalid is always
    refused, so a typo is reported instead of silently falling back to anonymous access.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        if scope.get("method") == "OPTIONS":  # CORS preflight carries no credentials
            return await self.app(scope, receive, send)
        key = key_from_headers(headers)
        household = None
        if key:
            try:
                household = verify(key).get("hh")
            except InvalidKey as e:
                return await _deny(send, str(e))
        elif required():
            return await _deny(send, "This MCP server needs an API key. Generate one at /connect and send it as "
                                     "'Authorization: Bearer <key>'.")
        token = KEY_HOUSEHOLD.set(household)
        try:
            await self.app(scope, receive, send)
        finally:
            KEY_HOUSEHOLD.reset(token)


async def _deny(send, message: str):
    body = json.dumps({"error": "invalid_api_key", "message": message}).encode()
    await send({"type": "http.response.start", "status": 401,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                            (b"www-authenticate", b'Bearer realm="foodforge"')]})
    await send({"type": "http.response.body", "body": body})
