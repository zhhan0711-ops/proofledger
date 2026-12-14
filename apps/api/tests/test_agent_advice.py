from types import SimpleNamespace

from app.services.agent_advice import build_business_advice


def test_agent_advice_uses_policy_engine_decision_and_real_missing_condition():
    evidence = SimpleNamespace(id="EV-COND-001", type="inspection", summary="验货记录显示商品状态待确认。")
    case = SimpleNamespace(evidence=[evidence])
    decision = SimpleNamespace(
        id="PDR-001", decision="insufficient_evidence", policy_selection_basis="policy_effective_at_request_time",
        conditions_missing_json=[{"condition":"item_condition_evidence", "reason":"缺少可追溯的商品状态材料。"}],
        clause_results_json=[{"policy_clause":"RET-CONDITION-03", "outcome":"missing", "detail":"缺少可追溯的商品状态材料。", "evidence_ids":[]}],
    )
    result = build_business_advice(case, {"contradictions": [], "missing_evidence": []}, decision)
    assert result["policy_decision"] == "insufficient_evidence"
    assert result["conclusion"] == "证据不足，暂不建议确认退换货资格"
    assert any("商品状态材料" in item["reason"] for item in result["issues"])
    assert result["next_actions"][0]["label"] == "补充缺失材料"


def test_agent_advice_drops_evidence_not_owned_by_current_case():
    evidence = SimpleNamespace(id="EV-OWNED", type="order_record", summary="订单已支付。")
    case = SimpleNamespace(evidence=[evidence])
    result = build_business_advice(case, {"contradictions": [{"description":"冲突", "evidence_ids":["EV-OTHER"]}], "missing_evidence": []}, None)
    assert result["technical"]["agent_evidence_ids"] == ["EV-OWNED"]
    assert "EV-OTHER" not in str(result)
