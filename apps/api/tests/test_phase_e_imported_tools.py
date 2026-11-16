import os
import uuid
import pytest
from app.testing import LifespanAsyncClient as ApiClient
from app.main import app
from app.database import SessionLocal
from app.models import AgentToolTrace, CaseBrief, CaseCandidate, Evidence
from app.schemas.agent_output import AgentOutputContract

pytestmark = pytest.mark.postgres_integration

def commit(kind, content, name):
    with ApiClient(app) as client:
        preview=client.post("/api/imports/batches",json={"data_type":kind,"filename":name,"csv_content":content,"data_classification":"anonymised_or_synthetic_only"})
        assert preview.status_code == 201, preview.text
        committed=client.post(f"/api/imports/batches/{preview.json()['batch_id']}/commit")
        assert committed.status_code == 200, committed.text

def imported_case():
    suffix=uuid.uuid4().hex[:10].upper(); order=f"ORD-E-{suffix}"; tracking=f"TRK-E-{suffix}"; refund=f"RFD-E-{suffix}"
    commit("orders",f"order_reference,customer_reference,order_created_at,amount,currency,fulfillment_status,tracking_number\n{order},CUST-{suffix},2026-11-01T00:00:00Z,75,USD,fulfilled,{tracking}\n",f"e-order-{suffix}.csv")
    commit("shipment_events",f"event_reference,order_reference,tracking_number,carrier,event_type,occurred_at,delivery_proof_reference\nSHP-E-{suffix},{order},{tracking},Carrier,delivered,2026-11-02T00:00:00Z,POD-{suffix}\n",f"e-shipment-{suffix}.csv")
    commit("customer_messages",f"message_reference,order_reference,sent_at,direction,channel,message_text\nMSG-E-{suffix},{order},2026-11-03T00:00:00Z,inbound,email,Synthetic non-receipt message\n",f"e-message-{suffix}.csv")
    commit("refund_requests",f"refund_request_reference,order_reference,requested_at,reason_code,requested_amount,currency,request_status,customer_statement\n{refund},{order},2026-11-04T00:00:00Z,item_not_received,75,USD,open,Synthetic request\n",f"e-refund-{suffix}.csv")
    with ApiClient(app) as client:
        candidate=next(item for item in client.get("/api/candidates").json() if item["refund_request"]["reference"]==refund)
        started=client.post(f"/api/candidates/{candidate['id']}/start-review")
        assert started.status_code == 200
    return suffix, refund, started.json()["case_id"]

class CapturingLiveProvider:
    name="live_test_provider"
    model="test-live-model"
    synthetic_analysis=False
    context=None
    def analyze(self, context):
        self.context=context
        evidence=context["evidence"]
        ids=[item["id"] for item in evidence]
        return AgentOutputContract.model_validate({
            "case_summary":{"case_id":context["case_id"],"summary":"Test live provider received case-scoped tool context."},
            "event_timeline":context["deterministic_timeline"],"evidence_inventory":evidence,
            "evidence_strength":{"level":"strong","rationale":"Test-only live provider; human review remains required.","evidence_ids":ids},
            "contradictions":[],"missing_evidence":[],
            "policy_references":[{"policy_code":"POLICY-NRD-001","title":"Policy","relevance":"Test policy","evidence_ids":[],"no_evidence_available":True}],
            "recommended_next_action":{"action":"Human review","reason":"Test-only live provider.","requires_human_confirmation":True,"evidence_ids":ids[:1]},
            "human_review_required":True,"limitations":["Test provider; no external AI request was made."]
        })

def test_imported_sandbox_analysis_uses_case_scoped_tools_and_brief_snapshot():
    os.environ["SANDBOX_MODE"]="true"; os.environ["ENABLE_SANDBOX_ANALYSIS"]="true"; os.environ["APP_ENVIRONMENT"]="development"
    suffix, refund, case_id=imported_case()
    with ApiClient(app) as client:
        analysis=client.post(f"/api/cases/{case_id}/agent-analyses",json={"mode":"sandbox"})
        assert analysis.status_code == 201, analysis.text
        latest=client.get(f"/api/cases/{case_id}/agent-analyses/latest").json()
        traces=latest["tool_traces"]
        assert {trace["tool_name"] for trace in traces} == {"search_order","get_shipment_timeline","get_customer_messages","lookup_refund_policy","calculate_evidence_completeness"}
        returned={item for trace in traces for item in trace["returned_evidence_ids"]}
        result=latest["result"]
        assert set(result["evidence_strength"]["evidence_ids"]).issubset(returned)
        assert result["_meta"]["analysis_kind"] == "imported_sandbox_deterministic"
        assert result["_meta"]["source_data_versions"]
        review=client.post(f"/api/cases/{case_id}/reviews",json={"analysis_id":latest["id"],"decision":"confirm_for_brief","notes":"Imported tool trace checked by Sandbox Reviewer."})
        assert review.status_code == 201
        brief=client.get(f"/api/cases/{case_id}/briefs").json()[-1]
        assert brief["snapshot_json"]["source_data_versions"] == result["_meta"]["source_data_versions"]

    with SessionLocal() as db:
        before=db.query(CaseBrief).filter_by(id=brief["id"]).one().snapshot_json
        assert db.query(AgentToolTrace).filter_by(analysis_id=latest["id"]).count() == 5
        imported_sources=[((item.content_json or {}).get("imported_record_type"),(item.content_json or {}).get("imported_record_id"),(item.content_json or {}).get("record_version")) for item in db.query(Evidence).filter_by(case_id=case_id)]
        assert len(imported_sources) == len(set(imported_sources))
        evidence_by_source={(record_type,record_id,version):item.id for item in db.query(Evidence).filter_by(case_id=case_id) for record_type,record_id,version in [((item.content_json or {}).get("imported_record_type"),(item.content_json or {}).get("imported_record_id"),(item.content_json or {}).get("record_version"))]}
        for trace in db.query(AgentToolTrace).filter_by(analysis_id=latest["id"]):
            assert set(trace.returned_evidence_ids_json).issubset({item.id for item in db.query(Evidence).filter_by(case_id=case_id)})
            for record in trace.returned_imported_records_json:
                key=(record["record_type"],record["id"],record["record_version"])
                assert key in evidence_by_source
        source_versions=brief["snapshot_json"]["source_data_versions"]
        assert len(source_versions) == len({(item["record_type"],item["id"],item["record_version"]) for item in source_versions})
        assert {
            (item["record_type"], item["id"], item["record_version"])
            for item in source_versions
        } == set(evidence_by_source)
    # A later imported version may update an active imported record, but cannot
    # alter the already confirmed Case Brief's source-data-version snapshot.
    commit("shipment_events",f"event_reference,order_reference,tracking_number,carrier,event_type,occurred_at,delivery_proof_reference\nSHP-E-{suffix},ORD-E-{suffix},TRK-E-{suffix},Carrier,delivered,2026-11-02T01:00:00Z,POD-{suffix}-V2\n",f"e-shipment-update-{suffix}.csv")
    with SessionLocal() as db:
        assert db.query(CaseBrief).filter_by(id=brief["id"]).one().snapshot_json == before
        candidate=next(item for item in db.query(CaseCandidate).all() if item.refund_request_reference == refund)
        assert any(item["record_type"] == "shipment_events_imported" and item["record_version"] == 2 for item in candidate.current_evidence_json["links"])

def test_imported_tool_trace_does_not_read_another_cases_data():
    os.environ["SANDBOX_MODE"]="true"; os.environ["ENABLE_SANDBOX_ANALYSIS"]="true"; os.environ["APP_ENVIRONMENT"]="development"
    _, other_ref, other_case=imported_case()
    _, target_ref, target_case=imported_case()
    with ApiClient(app) as client:
        assert client.post(f"/api/cases/{target_case}/agent-analyses",json={"mode":"sandbox"}).status_code == 201
        latest=client.get(f"/api/cases/{target_case}/agent-analyses/latest").json()
    returned={evidence_id for trace in latest["tool_traces"] for evidence_id in trace["returned_evidence_ids"]}
    with SessionLocal() as db:
        other_evidence={item.id for item in db.query(Evidence).filter_by(case_id=other_case)}
    assert returned.isdisjoint(other_evidence)
    assert all(target_case == trace["input_scope"].get("case_id",target_case) for trace in latest["tool_traces"] if "case_id" in trace["input_scope"])

def test_live_and_sandbox_analysis_share_the_imported_tool_layer():
    os.environ["SANDBOX_MODE"]="true"; os.environ["ENABLE_SANDBOX_ANALYSIS"]="true"; os.environ["APP_ENVIRONMENT"]="development"
    _, _, case_id=imported_case()
    provider=CapturingLiveProvider()
    try:
        with ApiClient(app) as client:
            sandbox=client.post(f"/api/cases/{case_id}/agent-analyses",json={"mode":"sandbox"})
            assert sandbox.status_code == 201
            sandbox_analysis=client.get(f"/api/cases/{case_id}/agent-analyses/latest").json()
            app.state.provider=provider
            live=client.post(f"/api/cases/{case_id}/agent-analyses",json={"mode":"live"})
            assert live.status_code == 201, live.text
            live_analysis=client.get(f"/api/cases/{case_id}/agent-analyses/latest").json()
    finally:
        app.state.provider=None
    assert provider.context["analysis_kind"] == "imported_sandbox_deterministic"
    expected={"search_order","get_shipment_timeline","get_customer_messages","lookup_refund_policy","calculate_evidence_completeness"}
    assert {item["tool_name"] for item in sandbox_analysis["tool_traces"]} == expected
    assert {item["tool_name"] for item in live_analysis["tool_traces"]} == expected
