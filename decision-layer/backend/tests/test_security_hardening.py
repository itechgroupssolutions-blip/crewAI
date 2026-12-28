"""Security regression tests from the live-attack audit.

Each test pins a fix that the audit found:
1. Uploaded filenames are sanitized at storage time (not just at download).
2. AUTH_MODE=test refuses to boot with the documented default JWT secret.
3. Invitation expiry is capped at the spec's 7 days.
4. Duplicate pending invitations for the same email are rejected.
5. The CORS wildcard widening was removed (methods/headers pinned to needs).
"""

from __future__ import annotations

import pytest
from conftest import create_company, new_user, user_headers


def _admin():
    admin = new_user()
    return admin, user_headers(admin["id"], admin["email"])


def test_upload_filename_is_sanitized_at_storage(client):
    _admin_user, headers = _admin()
    company = create_company(client, headers, name="SanitizeCo")

    resp = client.post(
        f"/api/data/files?company_id={company['id']}",
        files={"file": ("../../../etc/passwd.csv", b"x,y\n1,2\n", "text/csv")},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    name = resp.json()["original_name"]
    # sanitized: no traversal segments, no slashes, no leading dots
    assert "/" not in name and ".." not in name and not name.startswith(".")
    assert name == "passwd.csv"


def test_upload_rejects_absurd_expiry(client):
    _admin_user, headers = _admin()
    company = create_company(client, headers, name="ExpiryCo")
    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": "target@example.com", "role": "analyst", "expires_in_days": 14},
        headers=headers,
    )
    assert resp.status_code == 422, resp.text


def test_duplicate_pending_invitation_rejected(client):
    _admin_user, headers = _admin()
    company = create_company(client, headers, name="DupeCo")
    invited = new_user("duplicate@example.com")
    body = {"email": invited["email"], "role": "analyst"}

    resp1 = client.post(
        f"/api/companies/{company['id']}/invitations", json=body, headers=headers
    )
    assert resp1.status_code == 201, resp1.text
    resp2 = client.post(
        f"/api/companies/{company['id']}/invitations", json=body, headers=headers
    )
    assert resp2.status_code == 409, resp2.text

    # after expiry/removal the admin can re-invite: emulate expiry by waiting is not
    # a test — this test only asserts the pending-duplicate guard.


def test_cors_methods_are_pinned(client):
    # Preflight from a permitted origin must answer, not 500, and must not echo a
    # wildcard method list back. We assert the actual allow-methods header.
    resp = client.options(
        "/healthz",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-methods", "") != "*"
    assert resp.headers.get("access-control-allow-headers", "") != "*"


def test_test_mode_requires_explicit_secret():
    # Booting AUTH_MODE=test with the documented default secret must fail fast.

    import os

    import app.config as config_mod

    old = os.environ.get("TEST_JWT_SECRET")
    try:
        os.environ["TEST_JWT_SECRET"] = "change-me-local-test-secret"
        config_mod.get_settings.cache_clear()
        with pytest.raises(ValueError):
            config_mod.get_settings()
    finally:
        os.environ["TEST_JWT_SECRET"] = old or "test-jwt-secret-for-unit-tests-only"
        config_mod.get_settings.cache_clear()


def test_cors_evil_origin_preflight_is_not_echoed(client):
    resp = client.options(
        "/healthz",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    acao = resp.headers.get("access-control-allow-origin", "")
    assert "evil.example.com" not in acao
