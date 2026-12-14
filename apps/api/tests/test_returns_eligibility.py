import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from app.database import SessionLocal
from app.main import app
from app.models import Case, Evidence, InventorySnapshot, Order, OrderItem, PolicyDecisionRecord, ReturnExchangeRequest, ReturnPolicy
from app.services.eligibility import POLICY_SELECTION_BASIS, evaluate_request
from app.testing import LifespanAsyncClient as ApiClient

NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)
GOLDEN_SET = json.loads((Path(__file__).parents[1] / "app" / "evaluation" / "returns_eligibility_golden_set.json").read_text())


def build_case(db, *, final_sale=False, request_type="return", requested_at=None, condition_evidence=True, sku=None, available=5, snapshot_age=5):
    suffix = uuid4().hex[:12]
    sku = sku or f"SKU-{suffix}"
    case = Case(id=f"RET-{suffix}", title="Synthetic return eligibility case", claimant_statement="Synthetic sandbox request", dispute_type="return_request")
    order = Order(sandbox_order_ref=f"ORD-{suffix}", item_description="Synthetic item", amount=100, currency="USD", shipping_address="Synthetic address", fulfillment_status="fulfilled")
    case.order = order
    db.add(case); db.flush()
    item = OrderItem(id=f"ITEM-{suffix}", order_id=order.id, sku=sku, product_name="Synthetic item", quantity=1, unit_price=100, purchased_at=NOW - timedelta(days=10), final_sale=final_sale, returnable=True)
    db.add(item)
    evidence_ids = []
    if condition_evidence:
        evidence = Evidence(id=f"EVID-{suffix}", case_id=case.id, type="item_condition", source="synthetic_inspection", title="Synthetic condition photo", summary="Traceable synthetic condition evidence.", occurred_at=NOW - timedelta(days=1), reliability="high", content_json={})
        db.add(evidence); evidence_ids = [evidence.id]
    request = ReturnExchangeRequest(id=f"REQ-{suffix}", case_id=case.id, order_item_id=item.id, request_type=request_type, reason_code="changed_mind", requested_at=requested_at or NOW - timedelta(days=2), requested_quantity=1, requested_variant_json={"sku": sku} if request_type == "exchange" else None, item_condition_statement="Customer says item is unused.", condition_evidence_ids_json=evidence_ids)
    db.add(request)
    if request_type == "exchange":
        db.add(InventorySnapshot(id=f"INV-{suffix}", sku=sku, available_quantity=available, reserved_quantity=0, snapshot_at=NOW - timedelta(minutes=snapshot_age), source_reference="synthetic-inventory", data_origin="synthetic_sandbox"))
    db.commit()
    return case, request


def policy(db, **overrides):
    suffix = uuid4().hex[:12]
    row = ReturnPolicy(id=f"POL-{suffix}", policy_code=f"RET-{suffix}", version=1, effective_from=NOW - timedelta(days=90), effective_to=None, return_window_days=30, final_sale_rule="ineligible", condition_evidence_required=True, exchange_inventory_required=True, inventory_freshness_minutes=60, clauses_json={"RET-30D-01":"30-day return window"}, active=True)
    for key, value in overrides.items(): setattr(row, key, value)
    db.add(row); db.commit()
    return row


@pytest.mark.parametrize("golden", GOLDEN_SET, ids=lambda item: item["id"])
def test_returns_eligibility_golden_set(golden):
    with ApiClient(app):
        with SessionLocal() as db:
            scenario = golden["id"]
            policy(db)
            kwargs = {}
            if scenario == "RET-INELIGIBLE-LATE": kwargs["requested_at"] = NOW + timedelta(days=25)
            if scenario == "RET-INELIGIBLE-FINAL-SALE": kwargs["final_sale"] = True
            if scenario == "EXC-ELIGIBLE-IN-STOCK": kwargs.update(request_type="exchange", available=2)
            if scenario == "EXC-INELIGIBLE-OUT-OF-STOCK": kwargs.update(request_type="exchange", available=0)
            if scenario == "RET-INSUFFICIENT-CONDITION": kwargs["condition_evidence"] = False
            _, request = build_case(db, **kwargs)
            result = evaluate_request(db, request, evaluation_at=NOW)
    assert result.decision == golden["expected_decision"]
    assert result.clause_results


def test_stale_inventory_can_never_support_eligible():
    with ApiClient(app):
        with SessionLocal() as db:
            policy(db, inventory_freshness_minutes=10)
            _, request = build_case(db, request_type="exchange", available=3, snapshot_age=11)
            result = evaluate_request(db, request, evaluation_at=NOW)
    assert result.decision == "insufficient_evidence"
    assert result.inventory_freshness["is_fresh"] is False
    assert "fresh" in result.next_action.lower()


def test_traceable_conflicting_condition_evidence_requires_human_review():
    with ApiClient(app):
        with SessionLocal() as db:
            policy(db)
            case, request = build_case(db)
            evidence = db.get(Evidence, request.condition_evidence_ids_json[0])
            evidence.content_json = {"condition_conflict": True}
            db.commit()
            result = evaluate_request(db, request, evaluation_at=NOW)
    assert result.decision == "manual_review_required"
    assert request.condition_evidence_ids_json[0] in result.evidence_ids


def test_api_persists_versioned_decision_with_policy_selection_basis_and_human_gate():
    with ApiClient(app) as client:
        with SessionLocal() as db:
            policy(db)
            case, request = build_case(db)
            case_id, request_id = case.id, request.id
        created = client.post(f"/api/cases/{case_id}/eligibility-decisions", params={"request_id": request_id})
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["decision"] == "eligible"
        assert body["policy_selection_basis"] == POLICY_SELECTION_BASIS
        assert body["human_confirmation_required"] is True
        assert body["human_confirmation_status"] == "pending_human_confirmation"
        assert "refund" not in body["next_action"].lower() or "does not approve" in body["next_action"].lower()
        second = client.post(f"/api/cases/{case_id}/eligibility-decisions", params={"request_id": request_id})
        assert second.status_code == 201
    with SessionLocal() as db:
        records = db.query(PolicyDecisionRecord).filter_by(request_id=request_id).order_by(PolicyDecisionRecord.created_at).all()
        assert len(records) == 2 and records[1].supersedes_id == records[0].id


def test_existing_item_not_received_workflow_remains_available():
    with ApiClient(app) as client:
        response = client.get("/api/cases/SBX-NRD-001/deterministic-analysis")
    assert response.status_code == 200


def test_controlled_agent_explanation_and_human_confirmation_do_not_trigger_business_actions():
    with ApiClient(app) as client:
        with SessionLocal() as db:
            policy(db)
            case, request = build_case(db)
            case_id, request_id = case.id, request.id
        decision = client.post(f"/api/cases/{case_id}/eligibility-decisions", params={"request_id": request_id}).json()
        explanation = client.get(f"/api/cases/{case_id}/eligibility-decisions/{decision['id']}/agent-explanation")
        assert explanation.status_code == 200
        assert explanation.json()["decision_from_engine"] == "eligible"
        assert set(explanation.json()["tool_results"]) == {"get_order_items", "get_delivery_status", "get_return_policy", "get_item_condition_evidence", "check_exchange_inventory"}
        confirmed = client.post(f"/api/cases/{case_id}/eligibility-decisions/{decision['id']}/human-confirmations", json={"action":"confirm", "notes":"Human confirmation only."})
        assert confirmed.status_code == 200 and confirmed.json()["human_confirmation_status"] == "confirmed"
    with SessionLocal() as db:
        assert db.query(PolicyDecisionRecord).filter_by(id=decision["id"]).one().decision == "eligible"


def test_request_requires_an_order_item_owned_by_the_current_case():
    with ApiClient(app) as client:
        with SessionLocal() as db:
            policy(db)
            case, _ = build_case(db)
            case_id = case.id
        response = client.post(f"/api/cases/{case_id}/return-exchange-requests", json={"order_item_id":"missing-item", "request_type":"return", "reason_code":"changed_mind", "requested_at":NOW.isoformat(), "requested_quantity":1})
    assert response.status_code == 422
    assert response.json()["detail"]["field"] == "order_item_id"


def test_request_rejects_cross_case_and_non_condition_evidence():
    with ApiClient(app) as client:
        with SessionLocal() as db:
            policy(db)
            first, first_request = build_case(db)
            second, _ = build_case(db)
            wrong_item_id, second_case_id = first_request.order_item_id, second.id
            non_condition = Evidence(id=f"PAY-{uuid4().hex[:12]}", case_id=second_case_id, type="order_record", source="synthetic", title="Payment record", summary="Not a condition record", occurred_at=NOW, reliability="high", content_json={})
            db.add(non_condition); db.commit()
            non_condition_id = non_condition.id
        cross_case = client.post(f"/api/cases/{second_case_id}/return-exchange-requests", json={"order_item_id":wrong_item_id, "request_type":"return", "reason_code":"changed_mind", "requested_at":NOW.isoformat(), "requested_quantity":1})
        assert cross_case.status_code == 422 and cross_case.json()["detail"]["field"] == "order_item_id"
        with SessionLocal() as db:
            item_id = db.query(OrderItem).join(Order).filter(Order.case_id == second_case_id).first().id
        invalid_evidence = client.post(f"/api/cases/{second_case_id}/return-exchange-requests", json={"order_item_id":item_id, "request_type":"return", "reason_code":"changed_mind", "requested_at":NOW.isoformat(), "requested_quantity":1, "condition_evidence_ids_json":[non_condition_id]})
    assert invalid_evidence.status_code == 422
    assert invalid_evidence.json()["detail"]["field"] == "condition_evidence_ids_json"
