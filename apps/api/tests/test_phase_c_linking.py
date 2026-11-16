from app.testing import LifespanAsyncClient as ApiClient
from app.main import app
from app.database import SessionLocal
from app.models import CaseCandidate, CaseBrief

def commit(data_type, text, name):
    with ApiClient(app) as c:
        preview=c.post("/api/imports/batches",json={"data_type":data_type,"filename":name,"csv_content":text,"data_classification":"anonymised_or_synthetic_only"})
        assert preview.status_code==201
        committed=c.post(f"/api/imports/batches/{preview.json()['batch_id']}/commit")
        assert committed.status_code==200
        return preview.json()["batch_id"]

def test_order_reference_and_tracking_fallback_links():
    commit("orders","order_reference,order_created_at,amount,currency,fulfillment_status,tracking_number\nORD-C-ONE,2026-11-01T00:00:00Z,10,USD,fulfilled,TRK-C-ONE\nORD-C-TWO,2026-11-01T00:00:00Z,10,USD,fulfilled,TRK-C-TWO\n","c-orders.csv")
    batch=commit("shipment_events","event_reference,order_reference,tracking_number,carrier,event_type,occurred_at\nSHP-C-REF,ORD-C-ONE,,Carrier,delivered,2026-11-02T00:00:00Z\nSHP-C-TRACK,,TRK-C-ONE,Carrier,delivered,2026-11-02T00:01:00Z\nSHP-C-CONFLICT,ORD-C-ONE,TRK-C-TWO,Carrier,delivered,2026-11-02T00:02:00Z\n","c-shipment.csv")
    with ApiClient(app) as c: links=c.get(f"/api/import-links?batch_id={batch}").json()
    assert {x["linkage_method"] for x in links if x["linkage_status"]=="linked"} >= {"order_reference_exact","tracking_number_exact"}
    assert any(x["linkage_status"]=="conflicting" for x in links)

def test_customer_unique_ambiguous_and_unmatched_are_explicit():
    commit("orders","order_reference,customer_reference,order_created_at,amount,currency,fulfillment_status\nORD-C-CUST1,CUST-UNIQUE,2026-11-01T00:00:00Z,10,USD,fulfilled\nORD-C-CUST2,CUST-MULTI,2026-11-01T00:00:00Z,10,USD,fulfilled\nORD-C-CUST3,CUST-MULTI,2026-11-01T00:00:00Z,10,USD,fulfilled\n","c-customers.csv")
    batch=commit("customer_messages","message_reference,customer_reference,sent_at,direction,channel,message_text\nMSG-C-UNIQUE,CUST-UNIQUE,2026-11-02T00:00:00Z,inbound,email,synthetic\nMSG-C-AMB,CUST-MULTI,2026-11-02T00:00:00Z,inbound,email,synthetic\nMSG-C-NONE,CUST-NONE,2026-11-02T00:00:00Z,inbound,email,synthetic\n","c-messages.csv")
    with ApiClient(app) as c:
        links=c.get(f"/api/import-links?batch_id={batch}").json(); unresolved=c.get("/api/imports/unresolved").json()
    statuses={x["linkage_status"] for x in links}
    assert {"linked","ambiguous","unmatched"}.issubset(statuses)
    assert all(x["linkage_status"]!="linked" for x in unresolved)

def test_conflicting_refund_creates_no_candidate_and_matching_refund_is_deduped():
    commit("orders","order_reference,order_created_at,amount,currency,fulfillment_status\nORD-C-REFUND,2026-11-01T00:00:00Z,12,USD,fulfilled\n","c-refund-order.csv")
    bad=commit("refund_requests","refund_request_reference,order_reference,requested_at,reason_code,requested_amount,currency,request_status\nRFD-C-BAD,ORD-C-REFUND,2026-11-02T00:00:00Z,item_not_received,11,USD,open\n","c-refund-bad.csv")
    good="refund_request_reference,order_reference,requested_at,reason_code,requested_amount,currency,request_status\nRFD-C-GOOD,ORD-C-REFUND,2026-11-02T00:00:00Z,item_not_received,12,USD,open\n"
    commit("refund_requests",good,"c-refund-good.csv")
    with ApiClient(app) as c:
        bad_links=c.get(f"/api/import-links?batch_id={bad}").json(); candidates=c.get("/api/candidates").json()
    assert any(x["linkage_status"]=="conflicting" for x in bad_links)
    assert len([x for x in candidates if x["refund_request"]["reference"]=="RFD-C-GOOD"])==1
    # Same completed file is not a second candidate.
    commit("refund_requests",good,"c-refund-good-copy.csv")
    with ApiClient(app) as c: candidates=c.get("/api/candidates").json()
    assert len([x for x in candidates if x["refund_request"]["reference"]=="RFD-C-GOOD"])==1

def test_new_import_does_not_modify_confirmed_brief_snapshot():
    with SessionLocal() as db:
        brief=db.query(CaseBrief).first()
        before=brief.snapshot_json.copy() if brief else None
    commit("orders","order_reference,order_created_at,amount,currency,fulfillment_status\nORD-C-SNAPSHOT,2026-11-01T00:00:00Z,10,USD,fulfilled\n","c-snapshot.csv")
    if before is not None:
        with SessionLocal() as db: assert db.query(CaseBrief).first().snapshot_json==before
