"""Deterministic, non-executing return and exchange eligibility decisions."""

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from ..models import Evidence, InventorySnapshot, OrderItem, PolicyDecisionRecord, ReturnExchangeRequest, ReturnPolicy

ENGINE_VERSION = "returns-eligibility-1.0"
POLICY_SELECTION_BASIS = "policy_effective_at_request_time"


@dataclass
class DecisionResult:
    policy: ReturnPolicy | None
    decision: str
    conditions_met: list[dict]
    conditions_missing: list[dict]
    evidence_ids: list[str]
    clause_results: list[dict]
    next_action: str
    explanation: str
    inventory_snapshot: InventorySnapshot | None = None
    inventory_freshness: dict | None = None


def _utc(value: datetime) -> datetime:
    """Normalize persisted timestamps to UTC.

    API schemas require timezone-aware input.  Some PostgreSQL drivers return
    ``TIMESTAMPTZ`` columns as naive Python values in the session timezone;
    ProofLedger's historical persistence convention is UTC, so database reads
    are normalized here rather than rejecting otherwise valid stored records.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def select_policy(db: Session, requested_at: datetime) -> ReturnPolicy | None:
    """MVP policy selection: active policy effective exactly at request time."""
    when = _utc(requested_at)
    return (
        db.query(ReturnPolicy)
        .filter(ReturnPolicy.active.is_(True), ReturnPolicy.effective_from <= when)
        .filter((ReturnPolicy.effective_to.is_(None)) | (ReturnPolicy.effective_to >= when))
        .order_by(ReturnPolicy.effective_from.desc(), ReturnPolicy.version.desc())
        .first()
    )


def _clause(policy: ReturnPolicy | None, code: str, outcome: str, detail: str, evidence_ids: list[str] | None = None) -> dict:
    return {
        "policy_clause": code,
        "title": ((policy.clauses_json or {}).get(code) if policy else None) or code,
        "outcome": outcome,
        "detail": detail,
        "evidence_ids": evidence_ids or [],
    }


def _result(policy: ReturnPolicy | None, decision: str, met: list[dict], missing: list[dict], evidence_ids: list[str], clauses: list[dict], next_action: str, explanation: str, snapshot: InventorySnapshot | None = None, freshness: dict | None = None) -> DecisionResult:
    return DecisionResult(policy, decision, met, missing, sorted(set(evidence_ids)), clauses, next_action, explanation, snapshot, freshness)


def evaluate_request(db: Session, request: ReturnExchangeRequest, evaluation_at: datetime | None = None) -> DecisionResult:
    """Evaluate without writing or causing any funds, inventory, or fulfilment action."""
    now = _utc(evaluation_at or datetime.now(timezone.utc))
    item = db.get(OrderItem, request.order_item_id)
    policy = select_policy(db, request.requested_at)
    met: list[dict] = []
    missing: list[dict] = []
    clauses: list[dict] = []
    evidence_ids: list[str] = []
    if not policy:
        missing.append({"condition": "applicable_policy", "reason": "No active policy was effective at request time."})
        clauses.append(_clause(None, "POLICY-SELECTION-01", "missing", missing[-1]["reason"]))
        return _result(None, "insufficient_evidence", met, missing, evidence_ids, clauses, "Assign a policy or correct the request timestamp, then rerun eligibility.", "Eligibility cannot be determined without a policy effective at request time.")
    if not item:
        missing.append({"condition": "order_item", "reason": "The requested order item does not exist."})
        clauses.append(_clause(policy, "ORDER-ITEM-01", "missing", missing[-1]["reason"]))
        return _result(policy, "insufficient_evidence", met, missing, evidence_ids, clauses, "Link the request to a valid order item, then rerun eligibility.", "Eligibility cannot be determined without a traceable order item.")
    if request.requested_quantity > item.quantity:
        clauses.append(_clause(policy, "REQUEST-QUANTITY-01", "manual_review_required", "Requested quantity exceeds the quantity on the order item."))
        return _result(policy, "manual_review_required", met, missing, evidence_ids, clauses, "Human reviewer must reconcile the requested quantity with the order item.", "The request quantity conflicts with the recorded order item.")
    window_end = _utc(item.purchased_at).date().toordinal() + policy.return_window_days
    in_window = _utc(request.requested_at).date().toordinal() <= window_end
    if not in_window:
        clauses.append(_clause(policy, "RET-30D-01", "not_met", f"Request is outside the {policy.return_window_days}-day return window."))
        return _result(policy, "ineligible", met, missing, evidence_ids, clauses, "Human reviewer must confirm this ineligible eligibility record; no refund, fulfilment, or inventory action is permitted.", "The request is outside the applicable return window.")
    met.append({"condition": "return_window", "detail": f"Request is within the {policy.return_window_days}-day window."})
    clauses.append(_clause(policy, "RET-30D-01", "met", met[-1]["detail"]))
    if item.final_sale and policy.final_sale_rule == "ineligible":
        clauses.append(_clause(policy, "RET-FINAL-SALE-02", "not_met", "The order item is marked Final Sale."))
        return _result(policy, "ineligible", met, missing, evidence_ids, clauses, "Human reviewer must confirm this ineligible eligibility record; no refund, fulfilment, or inventory action is permitted.", "The item is Final Sale under the applicable policy.")
    if not item.returnable:
        clauses.append(_clause(policy, "RET-RETURNABLE-03", "not_met", "The order item is marked not returnable."))
        return _result(policy, "ineligible", met, missing, evidence_ids, clauses, "Human reviewer must confirm this ineligible eligibility record; no refund, fulfilment, or inventory action is permitted.", "The order item is not returnable.")
    met.append({"condition": "item_returnable", "detail": "The item is returnable and is not excluded by Final Sale."})
    clauses.append(_clause(policy, "RET-FINAL-SALE-02", "met", met[-1]["detail"]))
    condition_evidence = list(request.condition_evidence_ids_json or [])
    if policy.condition_evidence_required:
        # A requester statement is deliberately not used as condition confirmation.
        evidence = db.query(Evidence).filter(Evidence.case_id == request.case_id, Evidence.id.in_(condition_evidence)).all() if condition_evidence else []
        found = {row.id for row in evidence}
        if not found:
            missing.append({"condition": "item_condition_evidence", "reason": "A user item-condition statement has no traceable case evidence ID."})
            clauses.append(_clause(policy, "RET-CONDITION-03", "missing", missing[-1]["reason"]))
            return _result(policy, "insufficient_evidence", met, missing, evidence_ids, clauses, "Request traceable item-condition evidence from the reviewer or customer, then rerun eligibility.", "Item condition cannot be confirmed from a user statement alone.")
        evidence_ids.extend(sorted(found))
        if any((row.content_json or {}).get("condition_conflict") for row in evidence):
            clauses.append(_clause(policy, "RET-CONDITION-03", "manual_review_required", "Condition evidence contains an explicit conflict.", sorted(found)))
            return _result(policy, "manual_review_required", met, missing, evidence_ids, clauses, "Human reviewer must reconcile conflicting condition evidence.", "Condition evidence is traceable but conflicting.")
        met.append({"condition": "item_condition_evidence", "detail": "Traceable item-condition evidence is present.", "evidence_ids": sorted(found)})
        clauses.append(_clause(policy, "RET-CONDITION-03", "met", met[-1]["detail"], sorted(found)))
    if request.request_type == "exchange" and policy.exchange_inventory_required:
        target_sku = (request.requested_variant_json or {}).get("sku") or item.sku
        snapshot = (
            db.query(InventorySnapshot).filter_by(sku=target_sku).order_by(InventorySnapshot.snapshot_at.desc(), InventorySnapshot.id.desc()).first()
        )
        if not snapshot:
            missing.append({"condition": "exchange_inventory_snapshot", "reason": "No inventory snapshot exists for the requested exchange SKU."})
            clauses.append(_clause(policy, "EXCHANGE-INVENTORY-01", "missing", missing[-1]["reason"]))
            return _result(policy, "insufficient_evidence", met, missing, evidence_ids, clauses, "Obtain a fresh read-only inventory snapshot, then rerun eligibility.", "Exchange eligibility cannot be determined without an inventory snapshot.")
        age_minutes = max(0, int((now - _utc(snapshot.snapshot_at)).total_seconds() // 60))
        freshness = {"snapshot_id": snapshot.id, "snapshot_at": _utc(snapshot.snapshot_at).isoformat(), "evaluated_at": now.isoformat(), "age_minutes": age_minutes, "allowed_minutes": policy.inventory_freshness_minutes, "is_fresh": age_minutes <= policy.inventory_freshness_minutes}
        if not freshness["is_fresh"]:
            missing.append({"condition": "fresh_exchange_inventory_snapshot", "reason": "Inventory snapshot exceeds the policy freshness allowance.", "freshness": freshness})
            clauses.append(_clause(policy, "EXCHANGE-INVENTORY-FRESHNESS-01", "missing", missing[-1]["reason"]))
            return _result(policy, "insufficient_evidence", met, missing, evidence_ids, clauses, "Obtain a fresh read-only inventory snapshot; a stale snapshot cannot support eligible.", "The inventory snapshot is too old to support an eligible exchange decision.", snapshot, freshness)
        if snapshot.available_quantity < request.requested_quantity:
            clauses.append(_clause(policy, "EXCHANGE-INVENTORY-02", "not_met", "Fresh inventory snapshot has insufficient available quantity."))
            return _result(policy, "ineligible", met, missing, evidence_ids, clauses, "Human reviewer must confirm this ineligible eligibility record; no inventory reservation or fulfilment action is permitted.", "The fresh inventory snapshot does not show enough available quantity for the requested exchange.", snapshot, freshness)
        met.append({"condition": "exchange_inventory", "detail": "Fresh inventory snapshot has sufficient available quantity.", "inventory_snapshot_id": snapshot.id})
        clauses.append(_clause(policy, "EXCHANGE-INVENTORY-02", "met", met[-1]["detail"]))
        return _result(policy, "eligible", met, missing, evidence_ids, clauses, "Human reviewer must confirm eligibility. This record does not reserve inventory or trigger fulfilment.", "All deterministic exchange eligibility conditions are met; human confirmation remains required.", snapshot, freshness)
    return _result(policy, "eligible", met, missing, evidence_ids, clauses, "Human reviewer must confirm eligibility. This record does not approve a refund or trigger any external action.", "All deterministic return eligibility conditions are met; human confirmation remains required.")


def persist_decision(db: Session, request: ReturnExchangeRequest, evaluation_at: datetime | None = None) -> PolicyDecisionRecord:
    result = evaluate_request(db, request, evaluation_at)
    prior = db.query(PolicyDecisionRecord).filter_by(request_id=request.id).order_by(PolicyDecisionRecord.created_at.desc()).first()
    record = PolicyDecisionRecord(
        id=f"PDR-{uuid4().hex}", case_id=request.case_id, request_id=request.id,
        policy_id=result.policy.id if result.policy else None, policy_code=result.policy.policy_code if result.policy else None,
        policy_version=result.policy.version if result.policy else None, policy_selection_basis=POLICY_SELECTION_BASIS,
        decision=result.decision, conditions_met_json=result.conditions_met, conditions_missing_json=result.conditions_missing,
        evidence_ids_json=result.evidence_ids, clause_results_json=result.clause_results, next_action=result.next_action,
        explanation=result.explanation, inventory_snapshot_id=result.inventory_snapshot.id if result.inventory_snapshot else None,
        inventory_freshness_json=result.inventory_freshness, engine_version=ENGINE_VERSION,
        human_confirmation_required=True, human_confirmation_status="pending_human_confirmation", supersedes_id=prior.id if prior else None,
    )
    db.add(record)
    return record
