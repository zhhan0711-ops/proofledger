import pytest
from app.testing import LifespanAsyncClient as ApiClient
from pydantic import ValidationError
from app.main import app
from app.schemas.agent_output import AgentOutputContract
from app.models import AgentAnalysis, AuditLog
from app.database import SessionLocal

def payload(evidence_id="EV-001-04", human=True):
    return {"case_summary": {"case_id":"SBX-NRD-001"}, "event_timeline": [], "evidence_inventory": [], "evidence_strength": {"level":"strong","rationale":"test","evidence_ids":[evidence_id]}, "contradictions": [], "missing_evidence": [], "policy_references": [], "recommended_next_action": {"action":"Human review","reason":"test","requires_human_confirmation":True,"evidence_ids":[evidence_id]}, "human_review_required":human, "limitations":["Synthetic data"]}

class FakeProvider:
    name="fake"; model="fixed-test"
    def __init__(self, value): self.value=value
    def analyze(self, context):
        if isinstance(self.value, Exception): raise self.value
        return self.value

def call(value):
    app.state.provider = FakeProvider(value)
    with ApiClient(app) as c: return c.post("/api/cases/SBX-NRD-001/agent-analyses")

def test_fake_provider_creates_versioned_analysis_and_audit_log():
    response = call(AgentOutputContract.model_validate(payload()))
    assert response.status_code == 201
    with SessionLocal() as db:
        assert db.query(AgentAnalysis).filter_by(case_id="SBX-NRD-001").count() == 1
        assert db.query(AuditLog).filter_by(case_id="SBX-NRD-001", action="agent_analysis_generated").count() == 1

def test_repeated_analysis_preserves_old_version():
    with SessionLocal() as db:
        existing = [x.version for x in db.query(AgentAnalysis).filter_by(case_id="SBX-NRD-001").order_by(AgentAnalysis.version)]
    assert call(AgentOutputContract.model_validate(payload())).status_code == 201
    assert call(AgentOutputContract.model_validate(payload())).status_code == 201
    with SessionLocal() as db:
        versions=[x.version for x in db.query(AgentAnalysis).filter_by(case_id="SBX-NRD-001").order_by(AgentAnalysis.version)]
        assert versions[:len(existing)] == existing
        assert versions[-2:] == [len(existing) + 1, len(existing) + 2]

def test_cross_case_evidence_is_rejected_without_persistence():
    before = SessionLocal().query(AgentAnalysis).count()
    response=call(AgentOutputContract.model_validate(payload("EV-002-04")))
    assert response.status_code == 503
    assert SessionLocal().query(AgentAnalysis).count() == before

def test_contract_rejects_no_evidence_and_false_human_review():
    invalid=payload(); invalid["evidence_strength"]["evidence_ids"]=[]
    with pytest.raises(ValidationError): AgentOutputContract.model_validate(invalid)
    with pytest.raises(ValidationError): AgentOutputContract.model_validate(payload(human=False))

def test_invalid_schema_output_is_not_persisted():
    before=SessionLocal().query(AgentAnalysis).count()
    response=call({"not":"a contract"})
    assert response.status_code == 502
    assert SessionLocal().query(AgentAnalysis).count() == before
