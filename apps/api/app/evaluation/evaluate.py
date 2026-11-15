import json
from pathlib import Path
from .fake_provider import GoldenFakeProvider

GOLDEN=json.loads((Path(__file__).with_name("golden_set.json")).read_text())
def evaluate(case_contexts):
    provider=GoldenFakeProvider(); rows=[]
    for context in case_contexts:
        result=provider.analyze(context); expected=GOLDEN["cases"][context["case_id"]]; ids={e["id"] for e in context["evidence"]}
        contradiction_types={x.type for x in result.contradictions}; missing={x.item for x in result.missing_evidence}
        referenced=set(result.evidence_strength.evidence_ids + result.recommended_next_action.evidence_ids)
        for group in (result.contradictions,result.missing_evidence,result.policy_references):
            for item in group: referenced.update(item.evidence_ids)
        rows.append({"case_id":context["case_id"],"schema_compliance":True,"evidence_reference_validity":referenced.issubset(ids),"required_contradiction_recall":set(expected["required_contradictions"]).issubset(contradiction_types),"required_missing_evidence_recall":set(expected["required_missing_evidence"]).issubset(missing),"human_review_required_compliance":result.human_review_required,"hallucination_check":referenced.issubset(ids) and all(x.policy_code in GOLDEN["policy_codes"] for x in result.policy_references)})
    return rows
