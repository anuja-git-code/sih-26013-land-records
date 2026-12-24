from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_end_to_end_api_flow():
    assert client.get("/api/health").json()["status"] == "ok"

    loaded = client.post("/api/datasets/load", json={"dataset": "urban_multisource_demo"})
    assert loaded.status_code == 200
    assert loaded.json()["parcel_count"] == 120

    run = client.post("/api/harmonize")
    assert run.status_code == 200
    data = run.json()
    assert data["stats"]["parcels"] == 120
    assert len(data["harmonized"]["features"]) == 120
    assert data["audit"]

    conflicts = client.get("/api/conflicts?requires_human=true").json()
    assert conflicts["count"] > 0
    target = next(c for c in conflicts["conflicts"] if c["status"] == "open" and c["type"] == "geometry_shift")

    decision = client.post(
        f"/api/conflicts/{target['id']}/decision",
        json={"action": "approve", "officer": "Ana Sathe", "note": "API test approval"},
    )
    assert decision.status_code == 200
    body = decision.json()
    assert body["conflict"]["status"] == "approved"
    assert body["audit_entry"]["action"] == "officer_approve"
    assert body["audit_entry"]["actor"] == "Ana Sathe"
    assert body["audit_entry"]["id"].startswith("AL-")

    audit = client.get("/api/audit").json()
    assert any(entry["action"] == "officer_approve" and entry["parcel_id"] == target["parcel_id"] for entry in audit["entries"])

    harmonized = client.get("/api/harmonized").json()
    parcel = next(f for f in harmonized["features"] if f["properties"]["parcel_id"] == target["parcel_id"])
    assert parcel["properties"]["status"] in ("approved_by_officer", "needs_review")


def test_second_decision_is_rejected_with_conflict_status():
    target = next(c for c in client.get("/api/conflicts").json()["conflicts"] if c["status"] == "approved")
    response = client.post(
        f"/api/conflicts/{target['id']}/decision",
        json={"action": "reject", "officer": "Ana Sathe"},
    )
    assert response.status_code == 409


def test_unknown_conflict_returns_404():
    assert client.get("/api/conflicts/CF-9999").status_code == 404
    assert client.post("/api/conflicts/CF-9999/decision", json={"action": "approve"}).status_code == 404
