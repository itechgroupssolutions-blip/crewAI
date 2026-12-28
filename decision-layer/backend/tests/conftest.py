"""Pytest fixtures and helpers for the Decision Layer backend tests.

Strategy: the app is imported with a throwaway SQLite database + local JWT
verification (AUTH_MODE=test). Between tests, all app tables are emptied so
every test sees a pristine database.
"""

from __future__ import annotations

import os
import sys
import tempfile
import uuid

# Env must be set BEFORE importing the app.
_tmpdir = tempfile.mkdtemp(prefix="decision-layer-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdir}/test.db"
os.environ["AUTH_MODE"] = "test"
os.environ["TEST_JWT_SECRET"] = "test-jwt-secret-for-unit-tests-only"
os.environ["CORS_ORIGINS"] = "http://localhost:3000"

import pytest  # noqa: E402 - env must be set before any app import
from fastapi.testclient import TestClient  # noqa: E402 - see above

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.db.models import (  # noqa: E402
    AgentEvent,
    AgentMemory,
    AgentTask,
    BusinessUnit,
    Case,
    CaseMember,
    CaseStageHistory,
    Company,
    DataCleaningLog,
    DataFile,
    DataRow,
    DataSource,
    EvidenceItem,
    InvestigationReport,
    Invitation,
    Profile,
    RiskAssessment,
    UserBusinessUnit,
    UserRole,
    VerificationResult,
)
from app.db.session import _SessionFactory, init_db  # noqa: E402 - import order is deliberate
from app.main import app  # noqa: E402 - application import must follow env setup
from app.security import mint_test_jwt  # noqa: E402 - see above

# Create schema once per session.
init_db()


@pytest.fixture(autouse=True)
def clean_tables():
    """Empty all app tables before each test for isolation."""
    yield
    db = _SessionFactory()
    try:
        for table in (EvidenceItem.__table__, InvestigationReport.__table__, RiskAssessment.__table__, VerificationResult.__table__, AgentEvent.__table__, AgentMemory.__table__, AgentTask.__table__, CaseStageHistory.__table__, CaseMember.__table__, Case.__table__, DataCleaningLog.__table__, DataFile.__table__, DataRow.__table__, DataSource.__table__, Invitation.__table__, UserRole.__table__, UserBusinessUnit.__table__, BusinessUnit.__table__, Profile.__table__, Company.__table__):
            db.execute(table.delete())
        db.commit()
    finally:
        db.close()


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# Test identity helpers
# ---------------------------------------------------------------------------

def user_headers(user_id: str, email: str) -> dict[str, str]:
    token = mint_test_jwt(user_id, email, secret="test-jwt-secret-for-unit-tests-only")
    return {"Authorization": f"Bearer {token}"}


def new_user(email: str | None = None):
    """A fresh test user identity."""
    if email is None:
        email = f"user-{uuid.uuid4().hex[:10]}@example.com"
    return {"id": str(uuid.uuid4()), "email": email}


def auth_headers_for(user_id: str, email: str) -> dict[str, str]:
    return user_headers(user_id, email)


def create_company(test_client, headers, name="Test Company", slug=None):
    payload = {"name": name}
    if slug:
        payload["slug"] = slug
    resp = test_client.post("/api/companies", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def create_case(test_client, headers, company_id, name="Test Case", description=""):
    resp = test_client.post(
        "/api/cases",
        json={"company_id": company_id, "name": name, "description": description},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def list_members(test_client, headers, company_id):
    resp = test_client.get(f"/api/companies/{company_id}/members", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def list_company(test_client, headers):
    resp = test_client.get("/api/companies", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def get_overview(test_client, headers, company_id):
    resp = test_client.get(f"/api/overview?company_id={company_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()
