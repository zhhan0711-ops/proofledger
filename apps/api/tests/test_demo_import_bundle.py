import pytest
from app.testing import LifespanAsyncClient as ApiClient
from app.main import app

pytestmark = pytest.mark.postgres_integration

FILES = ("orders.csv", "shipment_events.csv", "customer_messages.csv", "refund_requests.csv")

def preview_and_commit(client, filename):
    response = client.get(f"/api/imports/demo-bundle/{filename}")
    assert response.status_code == 200
    preview = client.post("/api/imports/batches/preview", data={"data_type": filename.removesuffix(".csv")}, files={"file": (filename, response.content, "text/csv")})
    assert preview.status_code == 201, preview.text
    batch_id = preview.json()["batch_id"]
    committed = client.post(f"/api/imports/batches/{batch_id}/commit")
    assert committed.status_code == 200, committed.text
    return committed.json()["batch_id"]

def test_demo_import_bundle_uses_preview_commit_and_exposes_all_resolution_states():
    with ApiClient(app) as client:
        manifest = client.get("/api/imports/demo-bundle")
        assert manifest.status_code == 200
        assert tuple(manifest.json()["import_order"]) == FILES
        batches = {filename: preview_and_commit(client, filename) for filename in FILES}
        resolution = client.get("/api/review-queue/data-resolution")
        normal_queue = client.get("/api/review-queue")

    assert resolution.status_code == 200
    unresolved = [item for item in resolution.json()["items"] if item["source_batch"]["id"] in batches.values()]
    by_status = {item["linkage_status"]: item for item in unresolved}
    assert {"unmatched", "ambiguous", "conflicting"}.issubset(by_status)
    for status in ("unmatched", "ambiguous", "conflicting"):
        item = by_status[status]
        assert item["blocking_reason"]
        assert item["source_batch"]["id"] in batches.values()
        assert "count" in item["candidate_matches"]
        assert item["recommended_manual_action"]
    assert by_status["unmatched"]["source_batch"]["filename"] == "shipment_events.csv"
    assert by_status["conflicting"]["source_batch"]["filename"] == "shipment_events.csv"
    assert by_status["ambiguous"]["source_batch"]["filename"] == "customer_messages.csv"
    assert all(item["linkage_status"] == "linked" for item in normal_queue.json()["items"])
    assert any(item["refund_request"]["reference"] == "RFD-DEMO-LINK" for item in normal_queue.json()["items"])
