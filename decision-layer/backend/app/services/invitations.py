"""Invitation token helpers.

Tokens are single-use, expiring (7 days), and stored only as hashes — the raw
token is revealed once at creation and never persisted.
"""

from __future__ import annotations

import hashlib
import secrets

TOKEN_PREFIX_LEN = 10


def generate_token() -> tuple[str, str, str]:
    """Returns (raw_token, token_prefix, token_hash).

    token_prefix is a short non-sensitive display hint for admins (not a credential).
    """
    raw = secrets.token_urlsafe(32)
    prefix = raw[:TOKEN_PREFIX_LEN]
    return raw, prefix, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
