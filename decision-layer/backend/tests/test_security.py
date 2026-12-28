"""Security middleware: headers, request id, probes, error envelope."""

from __future__ import annotations


def test_healthz_and_readyz(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    resp = client.get("/readyz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ready"


def test_security_headers_present(client):
    resp = client.get("/healthz")
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "no-referrer"
    assert resp.headers.get("Content-Security-Policy")


def test_request_id_generated_and_returned(client):
    resp = client.get("/healthz")
    assert resp.headers.get("X-Request-ID")


def test_request_id_propagated_when_valid(client):
    resp = client.get("/healthz", headers={"X-Request-ID": "abc123-XYZdef456"})
    assert resp.headers.get("X-Request-ID") == "abc123-XYZdef456"


def test_request_id_regenerated_when_invalid(client):
    resp = client.get("/healthz", headers={"X-Request-ID": "<script>alert(1)</script>"})
    assert resp.headers.get("X-Request-ID") != "<script>alert(1)</script>"


def test_404_uses_consistent_envelope(client):
    resp = client.get("/no-such-route")
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Not found"}


def test_unmatched_post_returns_404_not_crash(client):
    resp = client.post("/no-such-route")
    assert resp.status_code == 404
