from ..schemas.agent_output import AgentOutputContract

class GoldenFakeProvider:
    name="golden-fake"; model="golden-set-1.0.0"
    def analyze(self, context):
        case_id=context["case_id"]
        common={"case_summary":{"case_id":case_id,"summary":"Synthetic Sandbox evidence analysis."},"event_timeline":context["deterministic_timeline"],"evidence_inventory":context["evidence"],"policy_references":[{"policy_code":"POLICY-NRD-001","title":"Item not received review","relevance":"Sandbox policy","evidence_ids":[],"no_evidence_available":True}],"human_review_required":True,"limitations":["Synthetic Sandbox data only; human review required."]}
        if case_id=="SBX-NRD-001": common.update({"evidence_strength":{"level":"strong","rationale":"Delivery status and proof align.","evidence_ids":["EV-001-03","EV-001-04"]},"contradictions":[],"missing_evidence":[],"recommended_next_action":{"action":"Review delivery evidence","reason":"Human verification remains required.","requires_human_confirmation":True,"evidence_ids":["EV-001-04"]}})
        elif case_id=="SBX-NRD-002": common.update({"evidence_strength":{"level":"contradictory","rationale":"Delivery evidence conflicts.","evidence_ids":["EV-002-03","EV-002-04"]},"contradictions":[{"description":"Address mismatch.","severity":"high","evidence_ids":["EV-002-04"],"type":"address_mismatch"},{"description":"GPS mismatch.","severity":"high","evidence_ids":["EV-002-04"],"type":"gps_mismatch"},{"description":"Delivery photo conflicts with order address.","severity":"high","evidence_ids":["EV-002-04"],"type":"delivery_photo_conflict"}],"missing_evidence":[],"recommended_next_action":{"action":"Request carrier investigation","reason":"Conflicting delivery evidence.","requires_human_confirmation":True,"evidence_ids":["EV-002-04"]}})
        else:
            ids=[item["id"] for item in context["evidence"]]
            common.update({"evidence_strength":{"level":"insufficient","rationale":"No terminal delivery evidence.","evidence_ids":ids[:2]},"contradictions":[],"missing_evidence":[{"item":"last_mile_delivery_confirmation","reason":"No delivery scan, signature, or photo exists.","priority":"high","evidence_ids":[],"no_evidence_available":True}],"recommended_next_action":{"action":"Request carrier trace","reason":"Terminal delivery proof is missing.","requires_human_confirmation":True,"evidence_ids":ids[:1]}})
        return AgentOutputContract.model_validate(common)
