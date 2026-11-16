from app.testing import LifespanAsyncClient as ApiClient
from app.main import app
from app.database import SessionLocal
from app.models import ImportedOrder

def upload(content: bytes, mapping=None):
    data = {"data_type": "orders"}
    if mapping is not None: data["column_mapping"] = mapping
    with ApiClient(app) as client:
        return client.post("/api/imports/batches/preview", data=data, files={"file": ("orders.csv", content, "text/csv")})

def test_preview_writes_only_batch_and_rows_then_commit_writes_records():
    response = upload(b"order_reference,order_created_at,amount,currency,fulfillment_status\nORD-B-PREVIEW,2026-11-01T00:00:00Z,10.00,USD,fulfilled\n")
    assert response.status_code == 201 and response.json()["status"] == "preview_ready"
    with SessionLocal() as db: assert db.query(ImportedOrder).filter_by(order_reference="ORD-B-PREVIEW").count() == 0
    with ApiClient(app) as client: committed = client.post(f"/api/imports/batches/{response.json()['batch_id']}/commit")
    assert committed.status_code == 200 and committed.json()["status"] == "imported"
    with SessionLocal() as db: assert db.query(ImportedOrder).filter_by(order_reference="ORD-B-PREVIEW", version_status="active").count() == 1

def test_commit_is_idempotent():
    response = upload(b"order_reference,order_created_at,amount,currency,fulfillment_status\nORD-B-IDEMPOTENT,2026-11-01T00:00:00Z,10.00,USD,fulfilled\n")
    batch_id = response.json()["batch_id"]
    with ApiClient(app) as client:
        assert client.post(f"/api/imports/batches/{batch_id}/commit").status_code == 200
        repeated = client.post(f"/api/imports/batches/{batch_id}/commit")
    assert repeated.json()["idempotent_reuse"] is True
    with SessionLocal() as db: assert db.query(ImportedOrder).filter_by(order_reference="ORD-B-IDEMPOTENT").count() == 1

def test_mapping_aliases_size_utf8_and_formula_safe_report():
    missing = upload(b"order_id,total\nORD-B-MAP,10\n")
    assert missing.status_code == 422
    aliased = upload(b"order_id,created_at,total,currency,status,unsafe\nORD-B-ALIAS,2026-11-01T00:00:00Z,10,USD,fulfilled,=1+1\n")
    assert aliased.status_code == 201 and "unsafe" in aliased.json()["unrecognized_columns"]
    oversized = upload(b"x" * 1_000_001)
    assert oversized.status_code == 422
    non_utf8 = upload(b"order_reference\n\xff\n")
    assert non_utf8.status_code == 422
    formula = upload(b"order_reference,order_created_at,amount,currency,fulfillment_status,merchant_reference\n=FORMULA,2026-11-01T00:00:00Z,=1+1,USD,fulfilled,@unsafe\n")
    batch_id = formula.json()["batch_id"]
    with ApiClient(app) as client: report = client.get(f"/api/imports/batches/{batch_id}/error-report.csv?status_filter=all")
    assert report.status_code == 200 and "'=FORMULA" in report.text and "'@unsafe" in report.text
