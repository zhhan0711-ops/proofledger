from app.testing import LifespanAsyncClient as ApiClient
from app.main import app
from app.schemas.agent_output import EvidenceStrength
from pydantic import ValidationError

def test_health_and_seeded_cases():
    with ApiClient(app) as client:
        assert client.get("/health").json() == {"status": "ok", "mode": "sandbox"}
        cases = client.get("/api/cases")
        assert cases.status_code == 200
        assert {case["id"] for case in cases.json()} == {"SBX-NRD-001", "SBX-NRD-002", "SBX-NRD-003", "DEMO-RET-001", "DEMO-EXC-001"}

def test_timeline_is_sorted_and_every_event_references_existing_evidence():
    with ApiClient(app) as client:
        detail = client.get("/api/cases/SBX-NRD-001").json()
        analysis = client.get("/api/cases/SBX-NRD-001/deterministic-analysis").json()
        valid_ids = {evidence["id"] for evidence in detail["evidence"]}
        timeline = analysis["event_timeline"]
        assert [item["timestamp"] for item in timeline] == sorted(item["timestamp"] for item in timeline)
        assert all(set(item["evidence_ids"]).issubset(valid_ids) for item in timeline)

def test_contradictory_case_detects_address_gps_and_time_conflicts():
    with ApiClient(app) as client:
        analysis = client.get("/api/cases/SBX-NRD-002/deterministic-analysis").json()
        found = {item["type"] for item in analysis["contradictions"]}
        assert {"address_mismatch", "gps_mismatch", "time_conflict"}.issubset(found)
        assert all(item["evidence_ids"] for item in analysis["contradictions"])

def test_audit_log_is_append_only_at_api_surface():
    with ApiClient(app) as client:
        before = client.get("/api/cases/SBX-NRD-001/audit-logs").json()
        created = client.post("/api/cases/SBX-NRD-001/audit-logs", json={"action": "review_note_added", "payload_json": {"note": "Sandbox review"}})
        assert created.status_code == 201
        after = client.get("/api/cases/SBX-NRD-001/audit-logs").json()
        assert len(after) == len(before) + 1
        assert client.put(f"/api/cases/SBX-NRD-001/audit-logs/{created.json()['id']}").status_code == 405
        assert client.delete(f"/api/cases/SBX-NRD-001/audit-logs/{created.json()['id']}").status_code == 405

def test_future_agent_contract_requires_evidence_or_explicit_absence():
    valid = EvidenceStrength(level="insufficient", rationale="No delivery scan exists.", no_evidence_available=True)
    assert valid.no_evidence_available is True
    try:
        EvidenceStrength(level="strong", rationale="Unsupported assertion")
        assert False, "Expected contract validation error"
    except ValidationError:
        pass

def test_agent_endpoint_is_safely_unavailable_without_an_api_key():
    with ApiClient(app) as client:
        response = client.post("/api/cases/SBX-NRD-001/agent-analyses")
        assert response.status_code == 503
        assert response.json()["detail"] == "OPENAI_API_KEY is not configured"
