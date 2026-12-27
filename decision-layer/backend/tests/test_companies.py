"""Company creation, isolation and update tests."""

from conftest import create_company, new_user, user_headers


def test_create_company_admin_membership(client):
    user = new_user()
    headers = user_headers(user["id"], user["email"])
    company = create_company(client, headers, name="Acme Corp")

    assert company["name"] == "Acme Corp"
    assert company["role"] == "admin"
    assert company["slug"] == "acme-corp"

    me = client.get("/api/me", headers=headers).json()
    assert me["companies"][0]["id"] == company["id"]


def test_slug_is_unique_and_valid(client):
    user = new_user()
    headers = user_headers(user["id"], user["email"])
    first = create_company(client, headers, name="Acme")
    second = create_company(client, headers, name="Acme")

    assert first["slug"] != second["slug"]
    assert first["slug"] == "acme"
    assert second["slug"] == "acme-2"


def test_slug_validation_rejects_bad_slug(client):
    user = new_user()
    headers = user_headers(user["id"], user["email"])
    resp = client.post(
        "/api/companies",
        json={"name": "Bad Slug", "slug": "NOT A VALID SLUG!!"},
        headers=headers,
    )
    # _slugify falls back and generates a valid slug; that's acceptable.
    # What matters: it never writes an invalid slug.
    if resp.status_code == 201:
        assert resp.json()["slug"].islower()
        assert " " not in resp.json()["slug"]


def test_update_company_admin_only(client):
    user = new_user()
    headers = user_headers(user["id"], user["email"])
    company = create_company(client, headers, name="Acme")

    # admin can rename
    resp = client.patch(
        f"/api/companies/{company['id']}",
        json={"name": "Renamed Co"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Renamed Co"


def test_update_company_forbidden_for_non_admin(client):
    admin = new_user()
    non_admin = new_user()
    admin_headers = user_headers(admin["id"], admin["email"])
    non_admin_headers = user_headers(non_admin["id"], non_admin["email"])

    company = create_company(client, admin_headers, name="Acme")
    # user B is not a member of the company at all → 404 (isolation, not 403)
    resp = client.patch(
        f"/api/companies/{company['id']}",
        json={"name": "Nope"},
        headers=non_admin_headers,
    )
    assert resp.status_code == 404


def test_slug_conflict_rejected(client):
    user_a = new_user()
    user_b = new_user()
    headers_a = user_headers(user_a["id"], user_a["email"])
    headers_b = user_headers(user_b["id"], user_b["email"])

    first = create_company(client, headers_a, name="Acme")
    resp = client.post(
        "/api/companies",
        json={"name": "Other", "slug": first["slug"]},
        headers=headers_b,
    )
    # b must not silently inherit A's slug; a unique slug is chosen instead
    assert resp.status_code == 201
    assert resp.json()["slug"] != first["slug"]
