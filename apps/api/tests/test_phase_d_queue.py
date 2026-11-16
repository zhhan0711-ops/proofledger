from app.testing import LifespanAsyncClient as ApiClient
from app.main import app
from app.database import SessionLocal
from app.models import Case

def commit(kind,content,name):
    with ApiClient(app) as c:
        p=c.post("/api/imports/batches",json={"data_type":kind,"filename":name,"csv_content":content,"data_classification":"anonymised_or_synthetic_only"}); assert p.status_code==201
        assert c.post(f"/api/imports/batches/{p.json()['batch_id']}/commit").status_code==200

def make_candidate(ref="D-ONE",amount="50"):
    commit("orders",f"order_reference,customer_reference,order_created_at,amount,currency,fulfillment_status,tracking_number\nORD-{ref},CUST-{ref},2026-11-01T00:00:00Z,{amount},USD,fulfilled,TRK-{ref}\n",f"d-order-{ref}.csv")
    commit("refund_requests",f"refund_request_reference,order_reference,requested_at,reason_code,requested_amount,currency,request_status,customer_statement\nRFD-{ref},ORD-{ref},2026-11-02T00:00:00Z,item_not_received,{amount},USD,open,synthetic\n",f"d-refund-{ref}.csv")
    with ApiClient(app) as c: return next(x for x in c.get("/api/candidates").json() if x["refund_request"]["reference"]==f"RFD-{ref}")

def test_queue_pagination_sorting_filters_and_score_breakdown():
    one=make_candidate("D-LOW","50"); two=make_candidate("D-HIGH","600")
    with ApiClient(app) as c:
        queue=c.get("/api/review-queue?page=1&page_size=1&currency=USD").json()
        low=c.get(f"/api/candidates/{one['id']}").json()
    assert queue["total"] >= 2 and queue["items"][0]["priority"]=="high"
    # Order (20), refund/customer statement (10), and no detected data
    # inconsistency (5) are deterministically present before shipment evidence.
    assert low["score"]["score"]==35 and low["score"]["score_version"]>=1
    assert {"order_record","shipment_events","last_mile_delivery","delivery_proof","customer_statement_or_refund","timeline","data_consistency"}.issubset(low["score"]["breakdown"])

def test_score_versions_and_start_review_is_idempotent_snapshot_immutable():
    candidate=make_candidate("D-SNAPSHOT","75")
    with ApiClient(app) as c:
        first=c.post(f"/api/candidates/{candidate['id']}/start-review").json(); second=c.post(f"/api/candidates/{candidate['id']}/start-review").json()
    assert first["case_id"]==second["case_id"] and second["reused"] is True
    with SessionLocal() as db: before=db.query(Case).filter_by(id=first["case_id"]).one().imported_data_snapshot_json
    commit("shipment_events","event_reference,order_reference,tracking_number,carrier,event_type,occurred_at,delivery_proof_reference\nSHP-D-SNAPSHOT,ORD-D-SNAPSHOT,TRK-D-SNAPSHOT,Carrier,delivered,2026-11-03T00:00:00Z,POD-D\n","d-shipment.csv")
    with ApiClient(app) as c: after=c.get(f"/api/candidates/{candidate['id']}").json()
    with SessionLocal() as db: assert db.query(Case).filter_by(id=first["case_id"]).one().imported_data_snapshot_json==before
    assert after["score"]["score"]>35 and after["score"]["score_version"]>candidate["score"]["score_version"]

def test_unresolved_excluded_from_normal_queue():
    commit("refund_requests","refund_request_reference,order_reference,requested_at,reason_code,requested_amount,currency,request_status\nRFD-D-NONE,ORD-D-NONE,2026-11-02T00:00:00Z,item_not_received,10,USD,open\n","d-none.csv")
    with ApiClient(app) as c: unresolved=c.get("/api/review-queue/data-resolution").json(); queue=c.get("/api/review-queue").json()
    assert any(x["linkage_status"]=="unmatched" for x in unresolved["items"])
    assert all(x["refund_request"]["reference"]!="RFD-D-NONE" for x in queue["items"])
