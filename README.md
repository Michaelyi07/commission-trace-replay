# Commission Calculation Trace — Schema, Generator, Readable Rendering & Replay

A dependency-free Python toolkit that makes every commission calculation
step-by-step understandable, replayable and verifiable by both sales staff
and finance. All monetary amounts are integers in **cents** (fen); no floats
are used in money math. All data is fictional — no real personal or enterprise
information and no client name appears anywhere.

## What is inside

| Path | Content |
|---|---|
| `trace_schema.json` | JSON Schema (draft 2020-12) of the trace: `inputs` / `version` / `match` / `steps` / `result` / `engine_version` |
| `src/model.py` | `compute()` pure calculation, `generate_trace()`, `content_hash()`, privacy guard |
| `src/rules.py` | Fixture rule table (5 rows) used by the generator |
| `src/render.py` | `render_trace_text(trace)` — one Chinese line per step |
| `src/replay.py` | `replay(trace)` — re-derives every step, reports the first divergent step |
| `src/schema_check.py` | Dependency-free validator for the schema subset used by `trace_schema.json` |
| `fixtures/samples.json` | 20 fictional calculation samples covering the rule space |
| `tests/test_commission_trace.py` | Snapshot / replay / tamper / schema / privacy tests |
| `verify_gates.py` | Per-acceptance-criterion mechanical gates |

## Trace structure

Each trace is self-contained: `version.rule_rows` embeds the exact rule rows
used, and `version.content_hash` is the SHA-256 of their canonical JSON.
`replay()` therefore needs no external database — it recomputes from
`inputs` + embedded `rule_rows` and compares field-by-field.

- **inputs** — payment id, receipt date, actual amount received, excluded
  payment details, contract signing date, transaction type, membership tier,
  space type, lease term, lead source, discount rate (bp), cumulative amount
  prior in current month, total already accrued under contract, and
  participants (`staff_id` + `role` only).
- **version** — rules table name, version number, effective period,
  `content_hash`, and the embedded `rule_rows`.
- **match** — hit rule row code + summary, plus non-hit rows with reasons.
- **steps** — base, one step per tier segment, discount coefficient, cap,
  one allocation step per participant, and rounding residual. Every step
  carries a formula such as `500000 × 300 ÷ 10000 = 15000`, its `input`, and
  its `output` in cents.
- **result** — amount per person and the total.
- **engine_version** — the calculation engine version.

Only participating staff IDs and roles ever appear. `find_forbidden_keys()`
scans recursively for personal-data field names (name, phone, email, address,
id number, employer, etc.) and the privacy test asserts zero hits over all
20 traces.

## 集成点（stub 对接点）

| Dependency | Order ref | Stub shape | Swap point |
|---|---|---|---|
| Commission rule table | This module, rules table module | `RULE_ROWS` list in `src/rules.py` | Replace `trace_for_inputs()` with a loader that reads rule rows from the production rules-table service; keep the row dict shape identical |
| Commission record / JSONB column | External ticket (not in this order) | `generate_trace()` returns a plain dict | Persist the dict into the commission record's trace column; no schema change needed on this side |

The rule engine itself, the statement workflow, and UI rendering are out of
scope for this order, as recorded in the proposal.

## 口径说明

- Tier rates are progressive (each segment applies to the portion of base
  within that band), expressed in basis points: `rate_bp / 10000`.
- Discount coefficient = `10000 − discount_rate_bp`; a 5% discount gives 9500.
- Cap = minimum of (discounted amount, contract cap remaining, month cap
  remaining). Cents are integers; floor division is used throughout.
- Allocation weights are normalised over the roles actually present and split
  evenly within a role; the residual after floor allocation is assigned to the
  owner. Residual is always non-negative and per-person amounts sum exactly to
  the capped total.

## Running

Requires Python 3.11 or newer. No third-party runtime dependencies.
Test runner: `pytest` (development only).

```bash
python -m pytest tests/ -v
python verify_gates.py
```

## Golden render sample (snapshot source)

`render_trace_text()` output for sample `S02` in `fixtures/samples.json`.
The snapshot test below extracts the block between the markers and compares it
line by line with the function output; regenerate it only when the rendering
format intentionally changes.

<!-- GOLDEN_START -->
提成计算说明｜回款 PAY-FICT-0002｜规则表 commission_rules_s6_fixture v2026.11-a｜引擎 1.1.0
命中规则 R-NEW-SILVER-BOOTH：新签·银卡·标准展位：前 50 万分 3%，超出 5%，封顶 25 万分
未命中：R-NEW-PLATINUM-SUITE（membership_tier 不符（silver ≠ platinum）；space_type 不符（booth ≠ suite））；R-RENEW-GOLD-OFFICE（transaction_type 不符（new ≠ renewal）；membership_tier 不符（silver ≠ gold）；space_type 不符（booth ≠ office））；R-RENEW-REFERRAL-SUITE（transaction_type 不符（new ≠ renewal）；membership_tier 不符（silver ≠ platinum）；space_type 不符（booth ≠ suite）；lead_source 不符（direct ≠ referral））
第1步 可计提基数：1200000 − 20000 = 1180000；input={"actual_amount_received_cents":1200000,"excluded_payments":[{"reason":"refund_deposit","amount_cents":20000}],"excluded_total_cents":20000}；output=1180000分
第2步 阶梯段 1：500000 × 300 ÷ 10000 = 15000；input={"segment_base_cents":500000,"rate_bp":300,"tier_index":1}；output=15000分
第3步 阶梯段 2：680000 × 500 ÷ 10000 = 34000；input={"segment_base_cents":680000,"rate_bp":500,"tier_index":2}；output=34000分
第4步 折扣系数：49000 × 9500 ÷ 10000 = 46550；input={"tier_subtotal_cents":49000,"discount_rate_bp":500,"coefficient_bp":9500}；output=46550分
第5步 封顶：min(46550, 250000, 80000) = 46550；input={"discounted_cents":46550,"contract_cap_remaining_cents":250000,"month_cap_remaining_cents":80000}；output=46550分
第6步 分配 SF-A001（owner）：46550 × 8000 ÷ 10000 = 37240；input={"staff_id":"SF-A001","role":"owner","weight_bp":8000,"weight_denominator_bp":10000,"role_member_count":1}；output=37240分
第7步 分配 SF-A002（assist）：46550 × 2000 ÷ 10000 = 9310；input={"staff_id":"SF-A002","role":"assist","weight_bp":2000,"weight_denominator_bp":10000,"role_member_count":1}；output=9310分
第8步 取整尾差：46550 − 46550 = 0；input={"capped_cents":46550,"allocated_cents":46550,"assigned_to":"SF-A001"}；output=0分
结果：SF-A001（owner）37240分；SF-A002（assist）9310分；合计 46550分
<!-- GOLDEN_END -->

## Verification

Raw command output with environment and versions is in the delivery record
embedded in the solution body. The mechanical gates map one-to-one to the
acceptance criteria: AC1 replay over all samples, AC2 tamper reports the
divergent step, AC3 render matches the golden block line by line.
