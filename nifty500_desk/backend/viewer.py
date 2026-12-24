"""Verify the signed-in viewer on a published private or team desk."""
from __future__ import annotations

import os
import threading
import time
from typing import Any

from fastapi import HTTPException, Request

_jwks_lock = threading.Lock()
_jwks_client = None
_jwks_issuer = ""


def published() -> bool:
    return os.environ.get("CURSOR_APP_ID", "").strip() != ""


def _issuer() -> str:
    return os.environ.get("CURSOR_APP_IDENTITY_ISSUER", "").strip() or "https://api.cursor.com/apps/identity"


def _token(request: Request) -> tuple[str, str]:
    v2 = (request.headers.get("x-cursor-identity-v2") or "").strip()
    if v2:
        return v2, "v2"
    person = (request.headers.get("x-cursor-identity") or "").strip()
    if person:
        return person, "person"
    return "", ""


def _client():
    global _jwks_client, _jwks_issuer
    issuer = _issuer()
    with _jwks_lock:
        if _jwks_client is None or _jwks_issuer != issuer:
            from jwt import PyJWKClient

            _jwks_client = PyJWKClient(issuer.rstrip("/") + "/keys", cache_keys=True)
            _jwks_issuer = issuer
        return _jwks_client


def current_viewer(request: Request) -> dict[str, Any]:
    if not published():
        return {"verified": True, "sub": "local", "stage": "production", "simulated": True}
    token, kind = _token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Sign in to open the paper book")
    try:
        import jwt

        key = _client().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            audience=os.environ.get("CURSOR_APP_ID", "").strip(),
            issuer=_issuer(),
            leeway=60,
        )
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Sign in to open the paper book") from exc
    sub = str(claims.get("sub") or "").strip()
    if not sub:
        raise HTTPException(status_code=401, detail="Sign in to open the paper book")
    if kind == "v2" and claims.get("ver") not in (2, "2"):
        raise HTTPException(status_code=401, detail="Sign in to open the paper book")
    stage = "preview" if claims.get("stage") == "preview" else "production"
    return {"verified": True, "sub": sub, "stage": stage, "simulated": False}


def paper_book_id(viewer: dict[str, Any]) -> int:
    return 2 if viewer.get("stage") == "preview" else 1


class RateLimit:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, list[float]] = {}

    def check(self, key: str, limit: int, window: float) -> None:
        now = time.monotonic()
        with self._lock:
            recent = [stamp for stamp in self._hits.get(key, []) if now - stamp < window]
            if len(recent) >= limit:
                raise HTTPException(status_code=429, detail="Too many requests. Wait a moment and try again.")
            recent.append(now)
            self._hits[key] = recent


LIMITS = RateLimit()
