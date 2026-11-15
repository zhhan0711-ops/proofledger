export type CaseListItem = { id: string; title: string; status: string; dispute_type: string; claimant_statement: string; evidence_count: number; created_at: string; data_origin: string };
export type Evidence = { id: string; type: string; source: string; title: string; summary: string; occurred_at: string | null; address: string | null; latitude: number | null; longitude: number | null; reliability: string; content_json: Record<string, unknown> };
export type CaseDetail = CaseListItem & { order: { sandbox_order_ref: string; item_description: string; amount: number; currency: string; shipping_address: string; fulfillment_status: string }; evidence: Evidence[] };
export type DeterministicAnalysis = { event_timeline: { timestamp: string | null; event_type: string; description: string; evidence_ids: string[]; confidence: string }[]; contradictions: { type: string; severity: string; description: string; evidence_ids: string[]; no_evidence_available: boolean }[] };
export type AuditLog = { id: number; case_id: string; actor_type: string; actor_id: string; action: string; payload_json: Record<string, unknown>; created_at: string };

