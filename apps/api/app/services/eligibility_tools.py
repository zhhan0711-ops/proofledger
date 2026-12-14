"""Read-only, case-scoped tools used to explain an Engine decision.

These tools intentionally contain no provider calls and no business-action API.
"""
from sqlalchemy.orm import Session

from ..models import Case, Evidence, InventorySnapshot, OrderItem, PolicyDecisionRecord, ReturnExchangeRequest, ReturnPolicy


class EligibilityTools:
    def __init__(self, db: Session, case: Case, request: ReturnExchangeRequest, record: PolicyDecisionRecord):
        self.db, self.case, self.request, self.record = db, case, request, record

    def get_order_items(self) -> list[dict]:
        return [{"id": x.id, "sku": x.sku, "product_name": x.product_name, "quantity": x.quantity, "final_sale": x.final_sale, "returnable": x.returnable} for x in self.db.query(OrderItem).filter_by(order_id=self.case.order.id).all()]

    def get_delivery_status(self) -> list[dict]:
        return [{"evidence_id": x.id, "type": x.type, "summary": x.summary, "occurred_at": x.occurred_at.isoformat() if x.occurred_at else None} for x in self.case.evidence if x.type in {"carrier_event", "carrier_status", "delivery_proof", "proof_of_delivery"}]

    def get_return_policy(self) -> dict | None:
        policy = self.db.get(ReturnPolicy, self.record.policy_id) if self.record.policy_id else None
        return {"id": policy.id, "policy_code": policy.policy_code, "version": policy.version, "clauses": policy.clauses_json, "selection_basis": self.record.policy_selection_basis} if policy else None

    def get_item_condition_evidence(self) -> list[dict]:
        allowed = set(self.request.condition_evidence_ids_json or [])
        return [{"evidence_id": x.id, "title": x.title, "summary": x.summary, "reliability": x.reliability} for x in self.case.evidence if x.id in allowed]

    def check_exchange_inventory(self) -> dict | None:
        snapshot = self.db.get(InventorySnapshot, self.record.inventory_snapshot_id) if self.record.inventory_snapshot_id else None
        return {"snapshot_id": snapshot.id, "sku": snapshot.sku, "available_quantity": snapshot.available_quantity, "snapshot_at": snapshot.snapshot_at.isoformat(), "freshness": self.record.inventory_freshness_json} if snapshot else None

    def build_eligibility_explanation(self) -> dict:
        """Returns an explanation; it cannot create a new eligibility decision."""
        return {
            "decision_from_engine": self.record.decision,
            "policy_clauses": self.record.clause_results_json,
            "conditions_met": self.record.conditions_met_json,
            "conditions_missing": self.record.conditions_missing_json,
            "evidence_ids": self.record.evidence_ids_json,
            "next_action": self.record.next_action,
            "human_confirmation_required": True,
            "limitation": "This controlled explanation does not approve refunds, inventory changes, fulfilment, or external notifications.",
        }
