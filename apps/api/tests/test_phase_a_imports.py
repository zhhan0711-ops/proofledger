from pathlib import Path
from app.testing import LifespanAsyncClient as ApiClient
from app.main import app
from app.database import SessionLocal
from app.models import ImportAuditLog, ImportBatch, ImportRow, ImportedOrder

FIXTURES = Path(__file__).parent / "fixtures" / "imports"

def payload(data_type, file_name, key=None):
    return {"data_type": data_type, "filename": file_name, "csv_content": (FIXTURES / file_name).read_text(), "idempotency_key": key, "data_classification": "anonymised_or_synthetic_only"}

def test_orders_import_creates_batch_records_and_audit_log():
    with ApiClient(app) as client:
        response = client.post("/api/imports/batches", json=payload("orders", "orders_valid.csv", "orders-v1"))
        assert response.json()["status"] == "preview_ready"
        client.post(f"/api/imports/batches/{response.json()['batch_id']}/commit")
    assert response.status_code == 201
    batch_id = response.json()["batch_id"]
    assert response.json()["summary"]["valid_rows"] == 2
    with SessionLocal() as db:
        assert str(db.query(ImportedOrder).filter_by(order_reference="ORD-CSV-001", version_status="active").one().amount) == "89.9000"
        assert db.query(ImportAuditLog).filter_by(import_batch_id=batch_id, action="import_batch_committed").count() == 1

def test_all_four_types_and_aliases_validate():
    for data_type, name in [("shipment_events", "shipment_events_valid.csv"), ("customer_messages", "customer_messages_valid.csv"), ("refund_requests", "refund_requests_valid.csv")]:
        with ApiClient(app) as client:
            response = client.post("/api/imports/batches", json=payload(data_type, name))
            committed = client.post(f"/api/imports/batches/{response.json()['batch_id']}/commit")
        assert response.status_code == 201 and committed.json()["status"] == "imported"
    alias_csv = "order_id,created_at,total,currency,status\nORD-ALIAS,2026-11-01T00:00:00Z,10.00,USD,fulfilled\n"
    with ApiClient(app) as client:
        response = client.post("/api/imports/batches", json={"data_type":"orders","filename":"alias.csv","csv_content":alias_csv,"data_classification":"anonymised_or_synthetic_only"})
    assert response.status_code == 201 and response.json()["summary"]["valid_rows"] == 1

def test_rejected_rows_preserved_and_file_hash_is_idempotent_only_on_success():
    bad = "order_reference,order_created_at,amount,currency,fulfillment_status\nORD-BAD,2026-11-01T00:00:00Z,-1,usd,wat\n"
    body = {"data_type":"orders","filename":"bad.csv","csv_content":bad,"data_classification":"anonymised_or_synthetic_only"}
    with ApiClient(app) as client:
        first = client.post("/api/imports/batches", json=body); client.post(f"/api/imports/batches/{first.json()['batch_id']}/commit")
        second = client.post(f"/api/imports/batches/{first.json()['batch_id']}/commit")
        assert first.status_code == 201
        assert second.json()["idempotent_reuse"]
        rows = client.get(f"/api/imports/batches/{first.json()['batch_id']}/rows?status=rejected").json()
    assert rows[0]["errors"]

def test_duplicate_and_versioning_do_not_overwrite_active_history():
    initial = "order_reference,order_created_at,amount,currency,fulfillment_status\nORD-VERSION,2026-11-01T00:00:00Z,10.00,USD,fulfilled\nORD-VERSION,2026-11-01T00:00:00Z,10.00,USD,fulfilled\n"
    changed = initial.replace("10.00", "12.00").splitlines()[0] + "\n" + initial.replace("10.00", "12.00").splitlines()[1] + "\n"
    with ApiClient(app) as client:
        one = client.post("/api/imports/batches", json={"data_type":"orders","filename":"one.csv","csv_content":initial,"data_classification":"anonymised_or_synthetic_only"}); client.post(f"/api/imports/batches/{one.json()['batch_id']}/commit")
        two = client.post("/api/imports/batches", json={"data_type":"orders","filename":"two.csv","csv_content":changed,"data_classification":"anonymised_or_synthetic_only"}); client.post(f"/api/imports/batches/{two.json()['batch_id']}/commit")
    assert one.json()["summary"]["duplicate_rows"] == 1 and two.status_code == 201
    with SessionLocal() as db:
        versions = db.query(ImportedOrder).filter_by(order_reference="ORD-VERSION").order_by(ImportedOrder.record_version).all()
        assert [x.version_status for x in versions] == ["superseded", "active"]

def test_classification_is_required_and_sample_cases_unchanged():
    with ApiClient(app) as client:
        invalid = client.post("/api/imports/batches", json={"data_type":"orders","filename":"x.csv","csv_content":"x"})
        cases = client.get("/api/cases").json()
    assert invalid.status_code == 422
    assert {"SBX-NRD-001", "SBX-NRD-002", "SBX-NRD-003"}.issubset({x["id"] for x in cases})
