from app.testing import LifespanAsyncClient as ApiClient
from app.main import app
from app.database import SessionLocal
from app.models import AgentAnalysis, AuditLog, CaseBrief
from app.schemas.agent_output import AgentOutputContract
from test_phase2 import FakeProvider, payload

def analyze(case_id="SBX-NRD-001"):
    app.state.provider = FakeProvider(AgentOutputContract.model_validate(payload()))
    with ApiClient(app) as client:
        assert client.post(f"/api/cases/{case_id}/agent-analyses").status_code == 201
    with SessionLocal() as db:
        return db.query(AgentAnalysis).filter_by(case_id=case_id).order_by(AgentAnalysis.id.desc()).first().id

def review(case_id, analysis_id, decision):
    with ApiClient(app) as client:
        return client.post(f"/api/cases/{case_id}/reviews", json={"analysis_id":analysis_id,"decision":decision,"notes":"Reviewer checked all cited Sandbox evidence."})

def test_no_analysis_cannot_be_reviewed():
    response=review("SBX-NRD-003", 99999, "confirm_for_brief")
    assert response.status_code == 400

def test_confirm_creates_brief_and_audit_log():
    analysis_id=analyze(); response=review("SBX-NRD-001", analysis_id, "confirm_for_brief")
    assert response.status_code == 201
    with SessionLocal() as db:
        assert db.query(CaseBrief).filter_by(case_id="SBX-NRD-001",analysis_id=analysis_id).count() == 1
        assert db.query(AuditLog).filter_by(case_id="SBX-NRD-001",action="review_confirm_for_brief").count() >= 1

def test_new_brief_versions_append_without_overwrite():
    first=analyze(); review("SBX-NRD-001",first,"confirm_for_brief")
    second=analyze(); review("SBX-NRD-001",second,"confirm_for_brief")
    with SessionLocal() as db:
        briefs=db.query(CaseBrief).filter_by(case_id="SBX-NRD-001").order_by(CaseBrief.version).all()
        assert len(briefs) >= 2 and briefs[-1].version == briefs[-2].version + 1
        assert briefs[-1].analysis_id != briefs[-2].analysis_id

def test_request_more_evidence_does_not_create_brief():
    analysis_id=analyze(); before=SessionLocal().query(CaseBrief).count()
    assert review("SBX-NRD-001",analysis_id,"request_more_evidence").status_code == 201
    assert SessionLocal().query(CaseBrief).count() == before

def test_export_equals_confirmed_snapshot_and_agent_cannot_change_it():
    analysis_id=analyze(); review("SBX-NRD-001",analysis_id,"confirm_for_brief")
    with SessionLocal() as db: brief=db.query(CaseBrief).filter_by(case_id="SBX-NRD-001").order_by(CaseBrief.id.desc()).first()
    with ApiClient(app) as client: exported=client.get(f"/api/cases/SBX-NRD-001/briefs/{brief.id}/export")
    assert exported.status_code == 200 and exported.json()["snapshot_json"] == brief.snapshot_json
    app.state.provider=FakeProvider(AgentOutputContract.model_validate(payload()))
    with ApiClient(app) as client: assert client.post("/api/cases/SBX-NRD-001/agent-analyses").status_code == 201
    with SessionLocal() as db: assert db.query(CaseBrief).filter_by(id=brief.id).first().snapshot_json == brief.snapshot_json
