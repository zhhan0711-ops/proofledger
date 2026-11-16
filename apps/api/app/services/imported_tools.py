"""Read-only, case-scoped tools for imported synthetic/anonymised data."""
import uuid
from datetime import datetime
from sqlalchemy.orm import Session
from ..models import AgentToolTrace, Case, Evidence, ImportBatch, ImportRow, ImportedCustomerMessage, ImportedOrder, ImportedRefundRequest, ImportedShipmentEvent
from .rules import build_timeline, find_contradictions

RECORD_MODELS = {
    "orders_imported": ImportedOrder,
    "shipment_events_imported": ImportedShipmentEvent,
    "customer_messages_imported": ImportedCustomerMessage,
    "refund_requests_imported": ImportedRefundRequest,
}

class ImportedCaseTools:
    """Tools may read only ID/version pairs frozen on this Case at Start Review."""
    def __init__(self, db: Session, case: Case, analysis_id: int):
        if case.data_origin != "imported_sandbox":
            raise ValueError("Imported-data tools are available only for imported Sandbox Cases")
        self.db, self.case, self.analysis_id = db, case, analysis_id
        snapshot = case.imported_data_snapshot_json or {}
        raw = [snapshot.get("order"), snapshot.get("refund_request"), *((snapshot.get("score") or {}).get("linked_records") or [])]
        self.scope = {(item.get("id"), item.get("version")) for item in raw if item and item.get("id") and item.get("version")}

    def _evidence_ids(self, record_type: str, record_id: str, version: int) -> list[str]:
        return [item.id for item in self.case.evidence if (item.content_json or {}).get("imported_record_type") == record_type and (item.content_json or {}).get("imported_record_id") == record_id and (item.content_json or {}).get("record_version") == version]

    def _record_version(self, record_type: str, record_id: str, version: int):
        if (record_id, version) not in self.scope:
            return None
        model = RECORD_MODELS[record_type]
        record = self.db.get(model, record_id)
        if not record or record.record_version != version:
            return None
        row = self.db.get(ImportRow, record.source_import_row_id)
        batch = self.db.get(ImportBatch, row.import_batch_id) if row else None
        return {"record_type":record_type,"id":record.id,"record_version":record.record_version,"import_batch_id":batch.id if batch else None}

    def _trace(self, name: str, input_scope: dict, records: list[dict], evidence_ids: list[str]):
        self.db.add(AgentToolTrace(id=f"trace_{uuid.uuid4().hex}",case_id=self.case.id,analysis_id=self.analysis_id,tool_name=name,input_scope_json=input_scope,returned_imported_records_json=records,returned_evidence_ids_json=evidence_ids))
        self.db.flush()
        return {"tool_name":name,"records":records,"evidence_ids":evidence_ids}

    def search_order(self):
        snapshot=(self.case.imported_data_snapshot_json or {}).get("order") or {}
        record=self._record_version("orders_imported",snapshot.get("id"),snapshot.get("version")) if snapshot else None
        ids=self._evidence_ids("orders_imported",record["id"],record["record_version"]) if record else []
        return self._trace("search_order",{"case_id":self.case.id,"allowed_record":"order snapshot"},[record] if record else [],ids)

    def get_shipment_timeline(self):
        records=[]; ids=[]
        for record_id, version in self.scope:
            record=self._record_version("shipment_events_imported",record_id,version)
            if record:
                records.append(record); ids.extend(self._evidence_ids("shipment_events_imported",record_id,version))
        return self._trace("get_shipment_timeline",{"case_id":self.case.id,"scope":"linked shipment records frozen on Case"},records,sorted(set(ids)))

    def get_customer_messages(self):
        records=[]; ids=[]
        for record_id, version in self.scope:
            record=self._record_version("customer_messages_imported",record_id,version)
            if record:
                records.append(record); ids.extend(self._evidence_ids("customer_messages_imported",record_id,version))
        return self._trace("get_customer_messages",{"case_id":self.case.id,"scope":"linked customer messages frozen on Case"},records,sorted(set(ids)))

    def lookup_refund_policy(self):
        return self._trace("lookup_refund_policy",{"policy_code":"POLICY-NRD-001","scope":"Sandbox item_not_received guidance"},[],[])

    def calculate_evidence_completeness(self):
        snapshot=(self.case.imported_data_snapshot_json or {}).get("score") or {}
        records=[]; ids=[]
        for item in snapshot.get("linked_records",[]):
            record=self._record_version(item["type"],item["id"],item["version"])
            if record:
                records.append(record); ids.extend(self._evidence_ids(item["type"],item["id"],item["version"]))
        return self._trace("calculate_evidence_completeness",{"score_version":snapshot.get("score_version"),"scope":"Case score snapshot"},records,sorted(set(ids)))

    def run_all(self):
        results={name:getattr(self,name)() for name in ("search_order","get_shipment_timeline","get_customer_messages","lookup_refund_policy","calculate_evidence_completeness")}
        allowed={evidence_id for result in results.values() for evidence_id in result["evidence_ids"]}
        evidence=[{"id":item.id,"type":item.type,"source":item.source,"summary":item.summary,"occurred_at":item.occurred_at.isoformat() if item.occurred_at else None,"address":item.address,"reliability":item.reliability} for item in self.case.evidence if item.id in allowed]
        versions=[]
        seen=set()
        for result in results.values():
            for record in result["records"]:
                key=(record["record_type"],record["id"],record["record_version"])
                if key not in seen: seen.add(key); versions.append(record)
        return {"case_id":self.case.id,"claim":self.case.claimant_statement,"analysis_kind":"imported_sandbox_deterministic","evidence":evidence,"deterministic_timeline":build_timeline([item for item in self.case.evidence if item.id in allowed]),"deterministic_contradictions":find_contradictions(self.case),"tool_results":results,"source_data_versions":versions}
