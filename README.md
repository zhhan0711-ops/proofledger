# ProofLedger

## ProofLedger｜退换货与争议证据审核工作台

面向中国电商售后与运营审核人员的匿名化/合成数据工作台。支持未收到货、退货与换货案件的证据整理、规则资格判断和人工审核。系统不会自动退款、拒绝、发货、锁库、修改库存、通知外部平台或连接真实平台。

演示流程：导入 CSV 或新建案件 → 在案件工作台补充证据/订单商品 → 运行证据分析或资格判断 → 记录人工审核 → 确认并导出 JSON 案件摘要。

## AI 售后审核中台

批量导入后，系统以确定性规则完成订单、物流和售后申请的关联、材料完整度检查、异常检测与审核优先级分流。候选案件会进入“可快速审核、待补充材料、异常待复核”之一；关联 ambiguous、unmatched 或 conflicting 的记录只进入数据待处理队列，不能进入正常审核。

规则判断引擎是退换货资格的唯一结论来源。Agent 只将案件事实、缺失/冲突材料、政策影响和人工下一步整理成中文建议，并可生成仅供复制的补件沟通草稿。草稿不会发送给买家、仓库、承运商或任何外部平台。

运营流程：CSV 导入 → 自动关联与分流 → 在售后审核队列按优先级处理 → 审核材料与规则判断 → Agent 建议/补件草稿 → 人工审核 → 确认并导出案件摘要。

## V2 Phase A — CSV import foundation

Phase A adds a database-only import foundation for **anonymised or synthetic data only**. It accepts the four CSV data types (`orders`, `shipment_events`, `customer_messages`, `refund_requests`) through an API contract; it does not connect to Shopify, Stripe, carrier, or payment platforms and is not presented as direct processing of customer PII.

Import batches retain a SHA-256, row-level validation result, duplicate lineage, normalized-content hash, and versioned imported records. PostgreSQL partial unique indexes ensure only one active natural reference exists. Confirmed Case Brief snapshots are not changed by this phase.

Run database migrations in Docker before starting the API:

```powershell
docker compose run --rm api alembic upgrade head
```

Sandbox-only AI Dispute Evidence & Chain-of-Custody Workspace for “item not received” disputes. It organizes synthetic order and delivery evidence, applies deterministic timeline/contradiction rules, produces an evidence-linked AI advisory, and requires a human review before creating a versioned JSON Case Brief.

## Workflow and architecture

Next.js/Tailwind calls FastAPI; FastAPI stores Cases, Evidence, analyses, reviews, briefs, and append-only audit events in PostgreSQL. Deterministic backend rules order timelines and detect address/GPS/time conflicts. The optional OpenAI Responses provider only summarizes supplied evidence under a structured contract; it cannot access payment, refund, logistics, notification, or blockchain tools.

`ANALYSIS_READY → HUMAN_REVIEW_REQUIRED → BRIEF_CONFIRMED | NEEDS_MORE_EVIDENCE | REVIEWED`

## Sandbox cases

- `SBX-NRD-001`: strong evidence — delivery status, proof of delivery, address and GPS align.
- `SBX-NRD-002`: contradictory evidence — address, GPS, and delivery-photo conflict.
- `SBX-NRD-003`: insufficient evidence — terminal delivery evidence is absent.

## Run

```bash
copy .env.example .env
docker compose up --build
```

Open `http://localhost:3000`. The API documentation is at `http://localhost:8000/docs`.

## Test

```bash
docker compose run --rm api pytest
docker compose run --rm web npm run build
```

Golden Set regression evaluation is in `apps/api/app/evaluation/golden_set.json`. The deterministic `GoldenFakeProvider` evaluates schema compliance, evidence-reference validity, required contradiction/missing-evidence recall, human-review compliance, and evidence/policy hallucination checks. It is not a real OpenAI evaluation.

## Guardrails

- All records are synthetic Sandbox data.
- The fixed reviewer is `sandbox.reviewer@proofledger.local`; authentication is deliberately out of scope.
- Audit records are append-only through the application API. They are not described or treated as immutable.
- Timeline ordering, evidence-reference checks, and address/GPS/time contradiction detection are deterministic backend rules.
- The product never automatically decides refunds, denials, chargebacks, penalties, payments, or external notifications.
- Phase 5 blockchain anchoring is out of scope.

## Technical debt

Current test warnings are tracked but intentionally not refactored in Phase 4: Starlette/AnyIO’s BlockingPortal deprecation requires a framework upgrade review; SQLAlchemy’s `datetime.utcnow()` warning requires a coordinated migration to timezone-aware UTC timestamps and migrations. Neither changes the tested workflow today.

## Phase 2 Agent

Set `OPENAI_API_KEY` and optionally `OPENAI_MODEL` to enable `POST /api/cases/{case_id}/agent-analyses`. The endpoint sends only the selected synthetic case context, requires structured output, rejects unknown evidence references, saves the result as an analysis record, and appends an audit entry. It never has tools for payments, refunds, platform actions, notifications, or blockchain writes.

