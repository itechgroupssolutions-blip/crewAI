"""Invitation flow tests: single-use, expiry, email match."""

from datetime import datetime, timedelta

from conftest import create_company, new_user, user_headers


def _invite_admin():
    admin = new_user()
    return admin, user_headers(admin["id"], admin["email"])


def test_invitation_create_and_accept(client):
    _admin, headers = _invite_admin()
    company = create_company(client, headers, name="Acme")

    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": "invited@example.com", "role": "analyst"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["email"] == "invited@example.com"
    assert body["role"] == "analyst"
    assert "token" in body
    assert body["token"].startswith(body["token_prefix"])


def test_invitation_accept_grants_membership(client):
    _admin, headers = _invite_admin()
    company = create_company(client, headers, name="Acme")

    invited = new_user("invited@example.com")
    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": invited["email"], "role": "analyst"},
        headers=headers,
    )
    token = resp.json()["token"]

    resp = client.post(
        "/api/invitations/accept",
        json={"token": token},
        headers=user_headers(invited["id"], invited["email"]),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["company_id"] == company["id"]
    assert resp.json()["role"] == "analyst"

    # the invited user now sees the company
    resp = client.get("/api/me", headers=user_headers(invited["id"], invited["email"]))
    assert any(c["id"] == company["id"] for c in resp.json()["companies"])


def test_invitation_is_single_use(client):
    _admin, headers = _invite_admin()
    company = create_company(client, headers, name="Acme")

    invited = new_user("invited@example.com")
    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": invited["email"], "role": "analyst"},
        headers=headers,
    )
    token = resp.json()["token"]
    h = user_headers(invited["id"], invited["email"])

    resp = client.post("/api/invitations/accept", json={"token": token}, headers=h)
    assert resp.status_code == 200

    # replay must fail
    resp = client.post("/api/invitations/accept", json={"token": token}, headers=h)
    assert resp.status_code == 409


def test_invitation_expiry_enforced(client):
    _admin, headers = _invite_admin()
    company = create_company(client, headers, name="Acme")

    invited = new_user("invited@example.com")
    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": invited["email"], "role": "analyst", "expires_in_days": 1},
        headers=headers,
    )
    token = resp.json()["token"]
    h = user_headers(invited["id"], invited["email"])

    # Backdate the invitation's expiration directly in the DB (the app never accepts
    # an expired token via a legitimate path — this simulates it).
    from app.db.models import Invitation
    from app.db.session import _SessionFactory

    db = _SessionFactory()
    invitation = db.query(Invitation).filter(Invitation.token_hash == __import__("hashlib").sha256(token.encode("utf-8")).hexdigest()).first()
    assert invitation is not None
    invitation.expires_at = datetime.now() - timedelta(days=1)
    db.commit()
    db.close()

    resp = client.post("/api/invitations/accept", json={"token": token}, headers=h)
    assert resp.status_code == 410


def test_invitation_email_must_match(client):
    _admin, headers = _invite_admin()
    company = create_company(client, headers, name="Acme")

    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": "alice@example.com", "role": "analyst"},
        headers=headers,
    )
    token = resp.json()["token"]

    # a different account tries to redeem the token
    other = new_user("bob@example.com")
    resp = client.post(
        "/api/invitations/accept",
        json={"token": token},
        headers=user_headers(other["id"], other["email"]),
    )
    assert resp.status_code == 403


def test_invitation_create_admin_only(client):
    admin = new_user()
    non_admin = new_user()
    admin_headers = user_headers(admin["id"], admin["email"])
    non_admin_headers = user_headers(non_admin["id"], non_admin["email"])

    company = create_company(client, admin_headers, name="Acme")

    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": "x@example.com", "role": "analyst"},
        headers=non_admin_headers,
    )
    assert resp.status_code == 404  # not a company member → isolation


def test_invitation_cannot_invite_self(client):
    admin, headers = _invite_admin()
    company = create_company(client, headers, name="Acme")

    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": admin["email"], "role": "analyst"},
        headers=headers,
    )
    assert resp.status_code == 422


def test_invitation_list_admin_only(client):
    _admin, headers = _invite_admin()
    company = create_company(client, headers, name="Acme")

    other = new_user()
    other_headers = user_headers(other["id"], other["email"])

    resp = client.get(f"/api/companies/{company['id']}/invitations", headers=other_headers)
    assert resp.status_code == 404
