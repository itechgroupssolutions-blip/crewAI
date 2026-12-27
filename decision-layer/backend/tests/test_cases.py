"""Case creation, visibility, transitions and members."""


from conftest import (
    create_case,
    create_company,
    new_user,
    user_headers,
)


def _admin_company(client):
    user = new_user()
    headers = user_headers(user["id"], user["email"])
    company = create_company(client, headers, name="Acme")
    return user, headers, company


def test_create_case_and_history(client):
    user, headers, company = _admin_company(client)

    case = create_case(client, headers, company["id"], name="Invoice Audit")

    assert case["stage"] == "draft"
    assert case["company_id"] == company["id"]
    assert case["created_by"] == user["id"]
    assert len(case["history"]) == 1
    assert case["history"][0]["to_stage"] == "draft"
    assert case["history"][0]["from_stage"] is None
    assert len(case["members"]) == 1
    assert case["members"][0]["access_level"] == "edit"


def test_stage_transition_happy_path(client):
    _user, headers, company = _admin_company(client)
    case = create_case(client, headers, company["id"])

    resp = client.post(
        f"/api/cases/{case['id']}/stage-transitions",
        json={"to_stage": "data_ready", "note": "Data cleaned"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["stage"] == "data_ready"
    assert len(body["history"]) == 2
    assert body["history"][-1]["from_stage"] == "draft"
    assert body["history"][-1]["to_stage"] == "data_ready"


def test_stage_transition_rejects_backward(client):
    _user, headers, company = _admin_company(client)
    case = create_case(client, headers, company["id"])

    # move forward
    client.post(
        f"/api/cases/{case['id']}/stage-transitions",
        json={"to_stage": "data_ready"},
        headers=headers,
    )

    # try to go back — rejected
    resp = client.post(
        f"/api/cases/{case['id']}/stage-transitions",
        json={"to_stage": "draft"},
        headers=headers,
    )
    assert resp.status_code == 422


def test_stage_transition_rejects_noop(client):
    _user, headers, company = _admin_company(client)
    case = create_case(client, headers, company["id"])

    resp = client.post(
        f"/api/cases/{case['id']}/stage-transitions",
        json={"to_stage": "draft"},
        headers=headers,
    )
    assert resp.status_code == 422


def test_stage_transition_validates_stage_name(client):
    _user, headers, company = _admin_company(client)
    case = create_case(client, headers, company["id"])

    resp = client.post(
        f"/api/cases/{case['id']}/stage-transitions",
        json={"to_stage": "not_a_stage"},
        headers=headers,
    )
    assert resp.status_code == 422


def test_full_stage_walk_to_closed(client):
    _user, headers, company = _admin_company(client)
    case = create_case(client, headers, company["id"])

    stages = ["data_ready", "findings", "action_proposed", "approval", "in_progress", "money_received", "closed"]
    for stage in stages:
        resp = client.post(
            f"/api/cases/{case['id']}/stage-transitions",
            json={"to_stage": stage},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text

    # closed is terminal
    resp = client.post(
        f"/api/cases/{case['id']}/stage-transitions",
        json={"to_stage": "draft"},
        headers=headers,
    )
    assert resp.status_code == 422


def test_case_visibility_scoped_to_company(client):
    _user, headers, company = _admin_company(client)
    other_user = new_user()
    other_headers = user_headers(other_user["id"], other_user["email"])

    case = create_case(client, headers, company["id"], name="Scoped Case")

    # other user cannot read the case
    resp = client.get(f"/api/cases/{case['id']}", headers=other_headers)
    assert resp.status_code == 404

    # other user's list of cases (in THEIR company) is empty
    resp = client.get("/api/cases", params={"company_id": company["id"]}, headers=other_headers)
    assert resp.status_code == 404


def test_list_cases_filters_by_company(client):
    _user, headers, company = _admin_company(client)
    create_case(client, headers, company["id"], name="Case One")
    create_case(client, headers, company["id"], name="Case Two")

    resp = client.get("/api/cases", params={"company_id": company["id"]}, headers=headers)
    assert resp.status_code == 200
    names = {c["name"] for c in resp.json()}
    assert names == {"Case One", "Case Two"}


def test_department_user_cannot_create_case(client):
    admin = new_user()
    dept = new_user()
    admin_headers = user_headers(admin["id"], admin["email"])
    dept_headers = user_headers(dept["id"], dept["email"])
    company = create_company(client, admin_headers, name="Acme")

    # grant dept a membership via invitation accept flow (no UI here)
    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": dept["email"], "role": "department_user"},
        headers=admin_headers,
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["token"]

    resp = client.post("/api/invitations/accept", json={"token": token}, headers=dept_headers)
    assert resp.status_code == 200, resp.text

    resp = client.post(
        "/api/cases",
        json={"company_id": company["id"], "name": "Not Allowed"},
        headers=dept_headers,
    )
    assert resp.status_code == 403

    # but they can see the cases the admin sees? No — dept_user only sees member cases
    admin_case = create_case(client, admin_headers, company["id"], name="Admin Case")
    resp = client.get("/api/cases", params={"company_id": company["id"]}, headers=dept_headers)
    assert resp.status_code == 200
    assert all(c["id"] != admin_case["id"] for c in resp.json())


def test_member_add_and_remove(client):
    admin = new_user()
    admin_headers = user_headers(admin["id"], admin["email"])
    company = create_company(client, admin_headers, name="Acme")

    target = new_user()
    target_headers = user_headers(target["id"], target["email"])

    # grant membership to target (invitation flow)
    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": target["email"], "role": "department_user"},
        headers=admin_headers,
    )
    token = resp.json()["token"]
    client.post("/api/invitations/accept", json={"token": token}, headers=target_headers)

    case = create_case(client, admin_headers, company["id"])

    resp = client.post(
        f"/api/cases/{case['id']}/members",
        json={"user_id": target["id"], "access_level": "view"},
        headers=admin_headers,
    )
    assert resp.status_code == 201, resp.text

    # duplicate add → 409
    resp = client.post(
        f"/api/cases/{case['id']}/members",
        json={"user_id": target["id"], "access_level": "view"},
        headers=admin_headers,
    )
    assert resp.status_code == 409

    # remove → 200
    resp = client.delete(f"/api/cases/{case['id']}/members/{target['id']}", headers=admin_headers)
    assert resp.status_code == 200

    # remove again → 404
    resp = client.delete(f"/api/cases/{case['id']}/members/{target['id']}", headers=admin_headers)
    assert resp.status_code == 404


def test_cross_company_member_add_blocked(client):
    admin = new_user()
    admin_headers = user_headers(admin["id"], admin["email"])
    company = create_company(client, admin_headers, name="Acme")

    outsider = new_user()

    case = create_case(client, admin_headers, company["id"])

    resp = client.post(
        f"/api/cases/{case['id']}/members",
        json={"user_id": outsider["id"], "access_level": "view"},
        headers=admin_headers,
    )
    assert resp.status_code == 404


def test_last_edit_member_cannot_be_removed(client):
    user, headers, company = _admin_company(client)
    case = create_case(client, headers, company["id"])

    # only edit member so far
    resp = client.delete(f"/api/cases/{case['id']}/members/{user['id']}", headers=headers)
    assert resp.status_code == 409


def test_member_cannot_transition_without_edit_access(client):
    admin = new_user()
    admin_headers = user_headers(admin["id"], admin["email"])
    company = create_company(client, admin_headers, name="Acme")

    view_user = new_user()
    view_headers = user_headers(view_user["id"], view_user["email"])

    # invite view_user and grant case view access only
    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": view_user["email"], "role": "department_user"},
        headers=admin_headers,
    )
    token = resp.json()["token"]
    client.post("/api/invitations/accept", json={"token": token}, headers=view_headers)

    case = create_case(client, admin_headers, company["id"])
    resp = client.post(
        f"/api/cases/{case['id']}/members",
        json={"user_id": view_user["id"], "access_level": "view"},
        headers=admin_headers,
    )
    assert resp.status_code == 201

    resp = client.post(
        f"/api/cases/{case['id']}/stage-transitions",
        json={"to_stage": "data_ready"},
        headers=view_headers,
    )
    assert resp.status_code == 404


def test_case_detail_includes_history(client):
    _user, headers, company = _admin_company(client)
    case = create_case(client, headers, company["id"])

    client.post(
        f"/api/cases/{case['id']}/stage-transitions",
        json={"to_stage": "data_ready", "note": "Data cleaned"},
        headers=headers,
    )

    resp = client.get(f"/api/cases/{case['id']}", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["history"]) == 2
    assert body["history"][1]["note"] == "Data cleaned"
