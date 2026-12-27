"""Cross-company isolation, team roles and overview tests."""

from conftest import (
    create_case,
    create_company,
    get_overview,
    list_members,
    new_user,
    user_headers,
)


def test_user_cannot_see_other_company_cases_list(client):
    a = new_user()
    a_headers = user_headers(a["id"], a["email"])
    company_a = create_company(client, a_headers, name="A Corp")
    create_case(client, a_headers, company_a["id"], name="A Case")

    b = new_user()
    b_headers = user_headers(b["id"], b["email"])

    # team list for A is not visible to B
    resp = client.get(f"/api/companies/{company_a['id']}/members", headers=b_headers)
    assert resp.status_code == 404

    resp = client.get("/api/cases", params={"company_id": company_a["id"]}, headers=b_headers)
    assert resp.status_code == 404

    resp = client.get("/api/overview", params={"company_id": company_a["id"]}, headers=b_headers)
    assert resp.status_code == 404


def test_team_list_and_role_change(client):
    admin = new_user()
    admin_headers = user_headers(admin["id"], admin["email"])
    company = create_company(client, admin_headers, name="Acme")

    alice = new_user("alice@example.com")
    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": alice["email"], "role": "department_user"},
        headers=admin_headers,
    )
    token = resp.json()["token"]
    client.post("/api/invitations/accept", json={"token": token}, headers=user_headers(alice["id"], alice["email"]))

    members = list_members(client, admin_headers, company["id"])
    assert {m["email"] for m in members} == {admin["email"], alice["email"]}

    # admin promotes alice to analyst
    resp = client.patch(
        f"/api/companies/{company['id']}/members/{alice['id']}",
        json={"role": "analyst"},
        headers=admin_headers,
    )
    assert resp.status_code == 200, resp.text

    members = list_members(client, admin_headers, company["id"])
    alice_member = next(m for m in members if m["email"] == alice["email"])
    assert alice_member["role"] == "analyst"


def test_last_admin_cannot_demoted(client):
    admin = new_user()
    admin_headers = user_headers(admin["id"], admin["email"])
    company = create_company(client, admin_headers, name="Acme")

    resp = client.patch(
        f"/api/companies/{company['id']}/members/{admin['id']}",
        json={"role": "analyst"},
        headers=admin_headers,
    )
    assert resp.status_code == 409


def test_overview_returns_counts(client):
    admin = new_user()
    headers = user_headers(admin["id"], admin["email"])
    company = create_company(client, headers, name="Acme")
    create_case(client, headers, company["id"], name="One")
    case2 = create_case(client, headers, company["id"], name="Two")
    client.post(
        f"/api/cases/{case2['id']}/stage-transitions",
        json={"to_stage": "data_ready"},
        headers=headers,
    )

    overview = get_overview(client, headers, company["id"])

    assert overview["total_cases"] == 2
    assert overview["total_members"] == 1
    assert overview["case_counts"]["draft"] == 1
    assert overview["case_counts"]["data_ready"] == 1
    assert len(overview["recent_history"]) >= 2


def test_overview_isolated_to_company(client):
    a = new_user()
    a_headers = user_headers(a["id"], a["email"])
    company_a = create_company(client, a_headers, name="A Corp")
    b = new_user()
    b_headers = user_headers(b["id"], b["email"])

    resp = client.get("/api/overview", params={"company_id": company_a["id"]}, headers=b_headers)
    assert resp.status_code == 404


def test_case_history_not_editable_via_api(client):
    admin = new_user()
    headers = user_headers(admin["id"], admin["email"])
    company = create_company(client, headers, name="Acme")
    case = create_case(client, headers, company["id"])

    # no endpoint updates history; assert that there is no PUT/PATCH/DELETE on history
    for method in ("put", "patch"):
        resp = getattr(client, method)(f"/api/cases/{case['id']}/history", headers=headers, json={})
        assert resp.status_code == 405
    resp = client.delete(f"/api/cases/{case['id']}/history", headers=headers)
    assert resp.status_code == 405
