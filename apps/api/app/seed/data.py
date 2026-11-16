from datetime import datetime, timezone
from sqlalchemy.orm import Session
from ..models import AuditLog, Case, Evidence, Order

def dt(value: str):
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

CASES = [
    {
        "id": "SBX-NRD-001", "title": "Headphones — delivery evidence available", "claim": "Customer reports that the parcel was not received.",
        "order": {"ref": "ORD-SBX-1001", "item": "Auralis Pro Headphones", "amount": 249.00, "address": "12 Harbour Street, Sydney NSW 2000", "status": "fulfilled"},
        "evidence": [
            ("EV-001-01", "order_record", "Merchant OMS", "Order paid and fulfilled", "Order record shows payment and shipment creation.", "2026-11-01T09:00:00", None, None, None, "high", {}),
            ("EV-001-02", "carrier_status", "Sandbox Carrier", "Carrier accepted parcel", "Carrier scanned the parcel at origin.", "2026-11-01T15:10:00", None, None, None, "high", {"status": "accepted"}),
            ("EV-001-03", "carrier_status", "Sandbox Carrier", "Delivered status", "Carrier reports delivered at the destination.", "2026-11-03T13:24:00", None, None, None, "high", {"status": "delivered"}),
            ("EV-001-04", "proof_of_delivery", "Sandbox Carrier", "Delivery photo and GPS", "Photo, GPS and recipient signature were captured at delivery.", "2026-11-03T13:23:00", "12 Harbour Street, Sydney NSW 2000", -33.8688, 151.2093, "high", {"expected_gps": {"lat": -33.8688, "lng": 151.2093}, "signature": "J. Smith"}),
            ("EV-001-05", "customer_statement", "Support Desk", "Customer reports non-receipt", "Customer opened a non-receipt request two days later.", "2026-11-05T10:15:00", None, None, None, "medium", {}),
        ],
    },
    {
        "id": "SBX-NRD-002", "title": "Smart tracker — delivery evidence conflicts", "claim": "Customer reports that the parcel was not received.",
        "order": {"ref": "ORD-SBX-1002", "item": "Smart Tracker", "amount": 59.00, "address": "88 King Street, Newtown NSW 2042", "status": "fulfilled"},
        "evidence": [
            ("EV-002-01", "order_record", "Merchant OMS", "Order paid and fulfilled", "Order record shows payment and shipment creation.", "2026-11-02T09:00:00", None, None, None, "high", {}),
            ("EV-002-02", "customer_statement", "Support Desk", "Customer reports non-receipt", "Customer says the parcel was not received.", "2026-11-04T09:00:00", None, None, None, "medium", {}),
            ("EV-002-03", "carrier_status", "Sandbox Carrier", "Delivered status", "Carrier reports delivered later that day.", "2026-11-04T15:45:00", None, None, None, "medium", {"status": "delivered"}),
            ("EV-002-04", "proof_of_delivery", "Sandbox Carrier", "Delivery photo and GPS", "Photo shows a different door; signature is unreadable.", "2026-11-04T15:44:00", "18 King Street, Newtown NSW 2042", -33.8910, 151.1800, "low", {"expected_gps": {"lat": -33.8970, "lng": 151.1785}, "signature": "unreadable"}),
            ("EV-002-05", "carrier_exception", "Sandbox Carrier", "Address validation failure", "Route recorded an address validation issue.", "2026-11-04T14:30:00", None, None, None, "medium", {}),
        ],
    },
    {
        "id": "SBX-NRD-003", "title": "Storage box — insufficient delivery evidence", "claim": "Customer reports that the parcel was not received after the estimated delivery date.",
        "order": {"ref": "ORD-SBX-1003", "item": "Foldable Storage Box", "amount": 35.00, "address": "5 Market Lane, Melbourne VIC 3000", "status": "in_transit"},
        "evidence": [
            ("EV-003-01", "order_record", "Merchant OMS", "Order paid and fulfilled", "Order record shows payment and shipment creation.", "2026-11-01T11:00:00", None, None, None, "high", {}),
            ("EV-003-02", "carrier_status", "Sandbox Carrier", "Label created", "A shipping label was created.", "2026-11-01T12:00:00", None, None, None, "medium", {"status": "label_created"}),
            ("EV-003-03", "carrier_status", "Sandbox Carrier", "Carrier accepted parcel", "Carrier scanned the parcel at origin; no later scans exist.", "2026-11-02T08:15:00", None, None, None, "medium", {"status": "accepted"}),
            ("EV-003-04", "customer_statement", "Support Desk", "Customer reports non-receipt", "Customer reports waiting beyond the stated delivery date.", "2026-11-08T10:30:00", None, None, None, "medium", {}),
        ],
    },
]

def seed_database(db: Session):
    if db.query(Case).count():
        return
    for data in CASES:
        case = Case(id=data["id"], title=data["title"], claimant_statement=data["claim"])
        order = data["order"]
        case.order = Order(sandbox_order_ref=order["ref"], item_description=order["item"], amount=order["amount"], currency="USD", shipping_address=order["address"], fulfillment_status=order["status"])
        for e in data["evidence"]:
            case.evidence.append(Evidence(id=e[0], type=e[1], source=e[2], title=e[3], summary=e[4], occurred_at=dt(e[5]), address=e[6], latitude=e[7], longitude=e[8], reliability=e[9], content_json=e[10]))
        db.add(case)
        db.flush()
        db.add(AuditLog(case_id=case.id, actor_type="system", actor_id="sandbox-seed", action="case_seeded", payload_json={"dataset": "synthetic-sandbox"}))
    db.commit()

