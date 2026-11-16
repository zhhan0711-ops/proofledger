from app.testing import LifespanAsyncClient as ApiClient
from app.main import app
from app.database import SessionLocal
from app.models import AgentAnalysis, AuditLog
from app.evaluation.fake_provider import GoldenFakeProvider

def payload(reference="MANUAL-001", evidence=True):
    return {"case_reference":reference,"customer_claim":"客户称未收到包裹","order_reference":f"ORD-{reference}","amount":12.5,"currency":"USD","fulfillment_status":"fulfilled","evidence":([{ "type":"order_record","source":"手动录入","title":"订单证据","captured_at":"2026-11-01T10:00:00Z","reliability":"high","content":{},"notes":"手动沙盒证据"}] if evidence else [])}

def test_create_manual_case_and_audit_log():
    with ApiClient(app) as c: response=c.post("/api/cases",json=payload())
    assert response.status_code==201 and response.json()["data_origin"]=="manual_sandbox"
    with SessionLocal() as db: assert db.query(AuditLog).filter_by(case_id="MANUAL-001",action="manual_sandbox_case_created").count()==1

def test_duplicate_reference_and_no_evidence_rejected():
    with ApiClient(app) as c:
        assert c.post("/api/cases",json=payload("MANUAL-002")).status_code==201
        assert c.post("/api/cases",json=payload("MANUAL-002")).status_code==409
        assert c.post("/api/cases",json=payload("MANUAL-NONE",False)).status_code==422

def test_manual_case_can_reach_analysis_review_brief():
    with ApiClient(app) as c: assert c.post("/api/cases",json=payload("MANUAL-003")).status_code==201
    app.state.provider=GoldenFakeProvider()
    with ApiClient(app) as c: assert c.post("/api/cases/MANUAL-003/agent-analyses").status_code==201
    with SessionLocal() as db: analysis=db.query(AgentAnalysis).filter_by(case_id="MANUAL-003").first()
    with ApiClient(app) as c:
        review=c.post("/api/cases/MANUAL-003/reviews",json={"analysis_id":analysis.id,"decision":"confirm_for_brief","notes":"人工审核确认"})
        assert review.status_code==201 and c.get("/api/cases/MANUAL-003/briefs").json()
