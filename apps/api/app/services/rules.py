from math import asin, cos, radians, sin, sqrt
from ..models import Case, Evidence

def _distance_meters(lat1, lon1, lat2, lon2):
    radius = 6371000
    dlat, dlon = radians(lat2-lat1), radians(lon2-lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1))*cos(radians(lat2))*sin(dlon/2)**2
    return 2 * radius * asin(sqrt(a))

def build_timeline(evidence: list[Evidence]):
    ordered = sorted(evidence, key=lambda item: (item.occurred_at is None, item.occurred_at, item.id))
    return [{
        "timestamp": item.occurred_at,
        "event_type": item.type,
        "description": item.summary,
        "evidence_ids": [item.id],
        "confidence": item.reliability if item.reliability in {"high", "medium", "low"} else "low",
    } for item in ordered]

def find_contradictions(case: Case):
    evidence = case.evidence
    results = []
    delivery = [e for e in evidence if e.type in {"delivery_confirmation", "proof_of_delivery"}]
    order_address = case.order.shipping_address.lower().strip()
    for item in delivery:
        if item.address and item.address.lower().strip() != order_address:
            results.append({"type": "address_mismatch", "severity": "high", "description": "Delivery evidence address does not match the order shipping address.", "evidence_ids": [item.id], "no_evidence_available": False})
        if item.latitude is not None and item.longitude is not None:
            expected = case.order.__dict__.get("_expected_gps")
            expected = item.content_json.get("expected_gps")
            if expected:
                distance = _distance_meters(item.latitude, item.longitude, expected["lat"], expected["lng"])
                # 100m is deliberately conservative for this Sandbox rule: it flags
                # a delivery scan materially outside the recorded destination point.
                if distance > 100:
                    results.append({"type": "gps_mismatch", "severity": "high", "description": f"Delivery GPS is {round(distance)}m from the expected delivery location.", "evidence_ids": [item.id], "no_evidence_available": False})
    status_events = [e for e in evidence if e.type == "carrier_status"]
    claims = [e for e in evidence if e.type == "customer_statement"]
    for status in status_events:
        if status.content_json.get("status") == "delivered" and status.occurred_at:
            for claim in claims:
                if claim.occurred_at and claim.occurred_at < status.occurred_at:
                    results.append({"type": "time_conflict", "severity": "medium", "description": "Customer non-receipt statement predates the recorded delivered status.", "evidence_ids": [status.id, claim.id], "no_evidence_available": False})
    return results

