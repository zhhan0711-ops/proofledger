from app.testing import LifespanAsyncClient as ApiClient
from app.main import app
from app.database import SessionLocal
from app.models import AgentAnalysis, CaseBrief
from app.evaluation.fake_provider import GoldenFakeProvider
from app.evaluation.evaluate import evaluate
from app.services.agent import build_context
from app.models import Case

def run_case(case_id, decision):
    app.state.provider=GoldenFakeProvider()
    with ApiClient(app) as c:
        assert c.get(f"/api/cases/{case_id}").status_code == 200
        assert c.get(f"/api/cases/{case_id}/deterministic-analysis").status_code == 200
        assert c.post(f"/api/cases/{case_id}/agent-analyses").status_code == 201
    with SessionLocal() as db: analysis=db.query(AgentAnalysis).filter_by(case_id=case_id).order_by(AgentAnalysis.id.desc()).first()
    with ApiClient(app) as c: return c.post(f"/api/cases/{case_id}/reviews",json={"analysis_id":analysis.id,"decision":decision,"notes":"Sandbox end-to-end review."})

def test_sandbox_end_to_end_cases():
    assert run_case("SBX-NRD-001","confirm_for_brief").status_code==201
    assert run_case("SBX-NRD-002","request_more_evidence").status_code==201
    assert run_case("SBX-NRD-003","request_more_evidence").status_code==201
    with ApiClient(app) as c:
        with SessionLocal() as db: brief=db.query(CaseBrief).filter_by(case_id="SBX-NRD-001").order_by(CaseBrief.id.desc()).first()
        assert c.get(f"/api/cases/SBX-NRD-001/briefs/{brief.id}/export").status_code==200

def test_golden_set_fake_provider_evaluation():
    with ApiClient(app): pass
    with SessionLocal() as db:
        contexts=[build_context(db.query(Case).filter_by(id=case_id).first()) for case_id in ("SBX-NRD-001","SBX-NRD-002","SBX-NRD-003")]
    rows=evaluate(contexts)
    assert len(rows)==3 and all(all(value is True for key,value in row.items() if key != "case_id") for row in rows)
