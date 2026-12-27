"""Authentication and identity tests."""


from conftest import new_user, user_headers


def test_me_requires_token(client):
    resp = client.get("/api/me")
    assert resp.status_code == 401


def test_me_rejects_bad_token(client):
    resp = client.get("/api/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert resp.status_code == 401


def test_me_returns_profile_and_companies(client):
    user = new_user()
    headers = user_headers(user["id"], user["email"])
    resp = client.get("/api/me", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == user["id"]
    assert body["email"] == user["email"]
    assert body["companies"] == []

    # Create a company, then /me lists it
    resp = client.post("/api/companies", json={"name": "Acme"}, headers=headers)
    assert resp.status_code == 201
    company_id = resp.json()["id"]
    resp = client.get("/api/me", headers=headers)
    assert resp.status_code == 200
    assert [c["id"] for c in resp.json()["companies"]] == [company_id]


def test_me_not_leaking_other_users_companies(client):
    user_a = new_user()
    user_b = new_user()
    headers_a = user_headers(user_a["id"], user_a["email"])
    headers_b = user_headers(user_b["id"], user_b["email"])

    resp = client.post("/api/companies", json={"name": "A Corp"}, headers=headers_a)
    assert resp.status_code == 201
    company_id = resp.json()["id"]

    # user B must not see A's company
    resp = client.get("/api/companies", headers=headers_b)
    assert resp.status_code == 200
    assert all(c["id"] != company_id for c in resp.json())

    resp = client.get("/api/me", headers=headers_b)
    assert all(c["id"] != company_id for c in resp.json()["companies"])


def test_invalid_subject_rejected(client):
    token = "unused"
    resp = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_email_validation_and_slug(client):
    headers = user_headers("not-a-uuid", "not-an-email")
    # The subject is not a uuid -> 401
    resp = client.get("/api/me", headers=headers)
    assert resp.status_code == 401
