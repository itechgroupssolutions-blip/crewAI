"""Token verification.

Two modes:
- "supabase": verify JWTs by calling the Supabase Auth API (the token is a
  Supabase access token signed with the project's JWT secret; we never ship
  that secret to the backend, so we ask Supabase to validate).
- "test": decode a locally signed HS256 JWT (unit tests / offline dev only).
"""

from __future__ import annotations

import httpx
import jwt
from fastapi import HTTPException, status

from app.config import get_settings

_settings = get_settings()


class VerifiedUser:
    """Minimal identity after verification."""

    __slots__ = ("id", "email")

    def __init__(self, id: str, email: str):
        self.id = id
        self.email = email

    def __repr__(self) -> str:  # never print secrets
        return f"VerifiedUser(id={self.id!r}, email={self.email!r})"


def verify_authorization_header(auth_header: str | None) -> VerifiedUser:
    """Parse + verify the Authorization header; raise HTTP 401 on failure."""
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = auth_header[len("Bearer "):].strip()
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")

    if _settings.auth_mode == "supabase":
        return _verify_supabase(token)
    return _verify_local(token)


def _verify_supabase(token: str) -> VerifiedUser:
    """Ask Supabase to validate the access token."""
    url = f"{_settings.supabase_url.rstrip('/')}/auth/v1/user"
    try:
        resp = httpx.get(
            url,
            headers={
                "apikey": _settings.supabase_anon_key,
                "Authorization": f"Bearer {token}",
            },
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth provider unavailable") from exc

    if resp.status_code != 200:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    try:
        data = resp.json()
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Auth provider error") from exc

    user_id = data.get("id")
    email = data.get("email")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Auth provider error")
    return VerifiedUser(id=str(user_id), email=str(email or ""))


def _verify_local(token: str) -> VerifiedUser:
    """Local JWT verification (tests / offline dev; NOT for production)."""
    try:
        claims = jwt.decode(token, _settings.test_jwt_secret, algorithms=[_settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc

    sub = claims.get("sub")
    if not sub:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return VerifiedUser(id=str(sub), email=str(claims.get("email", "")))


def mint_test_jwt(user_id: str, email: str, secret: str | None = None, expires_in: int = 900) -> str:
    """Mint a locally signed JWT (tests only)."""
    import time

    now = int(time.time())
    claims = {
        "sub": str(user_id),
        "email": email,
        "iat": now,
        "exp": now + expires_in,
    }
    return jwt.encode(claims, secret or _settings.test_jwt_secret, algorithm=_settings.jwt_algorithm)
