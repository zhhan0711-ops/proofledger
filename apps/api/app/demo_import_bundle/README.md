# Demo Import Bundle

Synthetic/anonymised-only CSV files for exercising the normal Preview → Commit import workflow.

Import in this order: `orders.csv`, `shipment_events.csv`, `customer_messages.csv`, then `refund_requests.csv`.

- `SHP-DEMO-LINK` becomes `linked`.
- `SHP-DEMO-UNMATCHED` becomes `unmatched`.
- `MSG-DEMO-AMB` becomes `ambiguous` because its customer reference maps to two orders.
- `SHP-DEMO-CONFLICT` becomes `conflicting` because its order reference and tracking number resolve to different orders.
- `RFD-DEMO-LINK` creates one normal Review Queue candidate.
