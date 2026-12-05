# -*- coding: utf-8 -*-
"""Commission trace model: rule matching, step computation, trace generation.

Pure standard library. All monetary values are integers in cents.
No personal data beyond participating staff_id + role is ever emitted.
"""
from __future__ import annotations

import copy
import hashlib
import json
from typing import Any

ENGINE_VERSION = "1.1.0"
SCHEMA_VERSION = "1.0.0"

INPUT_FIELDS = (
    "payment_id", "receipt_date", "actual_amount_received_cents",
    "excluded_payments", "contract_signing_date", "transaction_type",
    "membership_tier", "space_type", "lease_term_months", "lead_source",
    "discount_rate_bp", "cumulative_amount_prior_month_cents",
    "total_accrued_under_contract_cents", "participants",
)

MATCH_FIELDS = ("transaction_type", "membership_tier", "space_type", "lead_source")
ROLE_WEIGHT_FIELDS = ("owner", "assist")

# Exact key names that must never appear anywhere in a trace (privacy guard).
FORBIDDEN_KEYS = frozenset({
    "name", "full_name", "real_name", "phone", "mobile", "tel", "email",
    "address", "id_card", "id_number", "identity", "birthday", "gender",
    "company", "company_name", "enterprise", "enterprise_name", "customer_name",
})


def canonical_json(obj: Any) -> str:
    """Stable serialization used for content_hash and replay comparisons."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def content_hash(rule_rows: list[dict[str, Any]]) -> str:
    """SHA-256 over canonical JSON of the exact rule rows used by a trace."""
    return hashlib.sha256(canonical_json(rule_rows).encode("utf-8")).hexdigest()


def _match_rows(inputs: dict[str, Any], rule_rows: list[dict[str, Any]]):
    hit = None
    non_hit = []
    for row in rule_rows:
        reasons = []
        for field in MATCH_FIELDS:
            expected = row.get(field, "*")
            if expected != "*" and inputs[field] != expected:
                reasons.append(f"{field} 不符（{inputs[field]} ≠ {expected}）")
        min_lease = row.get("min_lease_term_months", 0)
        max_lease = row.get("max_lease_term_months")
        lease = inputs["lease_term_months"]
        if lease < min_lease:
            reasons.append(f"租期不足（{lease} < {min_lease} 月）")
        if max_lease is not None and lease > max_lease:
            reasons.append(f"租期超限（{lease} > {max_lease} 月）")
        if reasons:
            non_hit.append({"code": row["code"], "reason": "；".join(reasons)})
        elif hit is None:
            hit = row
    if hit is None:
        raise ValueError("no rule row matched the given inputs")
    match = {
        "hit_rule_code": hit["code"],
        "hit_rule_summary": hit["summary"],
        "non_hit_rows": non_hit,
    }
    return hit, match


def _step(no: int, kind: str, label: str, formula: str,
          step_input: dict[str, Any], output_cents: int) -> dict[str, Any]:
    return {
        "step_no": no,
        "kind": kind,
        "label": label,
        "formula": formula,
        "input": step_input,
        "output_cents": output_cents,
    }


def compute(inputs: dict[str, Any], rule_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Re-derive match + steps + result from inputs and rule rows.

    This single pure function is used by BOTH generate_trace() and replay().
    Integer division (//) is used everywhere; no floats enter money math.
    """
    row, match = _match_rows(inputs, rule_rows)
    steps: list[dict[str, Any]] = []
    no = 1

    excluded = inputs["excluded_payments"]
    excluded_total = sum(item["amount_cents"] for item in excluded)
    base = inputs["actual_amount_received_cents"] - excluded_total
    if base < 0:
        raise ValueError("base amount must not be negative")
    terms = [str(inputs["actual_amount_received_cents"])]
    terms += [str(item["amount_cents"]) for item in excluded]
    base_formula = " − ".join(terms) + f" = {base}"
    steps.append(_step(no, "base", "可计提基数", base_formula, {
        "actual_amount_received_cents": inputs["actual_amount_received_cents"],
        "excluded_payments": copy.deepcopy(excluded),
        "excluded_total_cents": excluded_total,
    }, base))
    no += 1

    tier_subtotal = 0
    lower = 0
    for idx, tier in enumerate(row["tiers"], start=1):
        upper = tier.get("up_to_cents")
        upper = base if upper is None else min(upper, base)
        segment = max(0, upper - lower)
        rate = tier["rate_bp"]
        amount = segment * rate // 10000
        tier_subtotal += amount
        steps.append(_step(no, "tier_segment", f"阶梯段 {idx}",
                           f"{segment} × {rate} ÷ 10000 = {amount}", {
                               "segment_base_cents": segment,
                               "rate_bp": rate,
                               "tier_index": idx,
                           }, amount))
        no += 1
        lower = upper
        if lower >= base:
            break

    discount_rate = inputs["discount_rate_bp"]
    coefficient = max(0, 10000 - discount_rate)
    discounted = tier_subtotal * coefficient // 10000
    steps.append(_step(no, "discount", "折扣系数",
                       f"{tier_subtotal} × {coefficient} ÷ 10000 = {discounted}", {
                           "tier_subtotal_cents": tier_subtotal,
                           "discount_rate_bp": discount_rate,
                           "coefficient_bp": coefficient,
                       }, discounted))
    no += 1

    contract_cap = max(0, int(row["cap_cents"]) - inputs["total_accrued_under_contract_cents"])
    month_cap = max(0, int(row["monthly_cap_cents"]) - inputs["cumulative_amount_prior_month_cents"])
    capped = min(discounted, contract_cap, month_cap)
    steps.append(_step(no, "cap", "封顶",
                       f"min({discounted}, {contract_cap}, {month_cap}) = {capped}", {
                           "discounted_cents": discounted,
                           "contract_cap_remaining_cents": contract_cap,
                           "month_cap_remaining_cents": month_cap,
                       }, capped))
    no += 1

    participants = inputs["participants"]
    # Role buckets: weights are normalised over the roles actually present,
    # then split evenly inside a bucket. All divisions floor, so residual >= 0.
    present_roles = list(dict.fromkeys(p["role"] for p in participants))
    bp_denominator = sum(int(row["allocation_bp"][r]) for r in present_roles)
    role_counts = {r: sum(1 for p in participants if p["role"] == r) for r in present_roles}
    allocations: list[int] = []
    for person in participants:
        role = person["role"]
        weight = int(row["allocation_bp"][role])
        count = role_counts[role]
        bucket = capped * weight // bp_denominator
        raw = bucket // count
        allocations.append(raw)
        formula = (f"{capped} × {weight} ÷ {bp_denominator}" +
                   (f" ÷ {count}" if count > 1 else "") + f" = {raw}")
        steps.append(_step(no, "allocation", f"分配 {person['staff_id']}（{role}）",
                           formula, {
                               "staff_id": person["staff_id"],
                               "role": role,
                               "weight_bp": weight,
                               "weight_denominator_bp": bp_denominator,
                               "role_member_count": count,
                           }, raw))
        no += 1

    residual = capped - sum(allocations)
    if residual < 0:
        raise AssertionError("residual must be non-negative with floor allocation")
    owner_index = next((i for i, p in enumerate(participants) if p["role"] == "owner"), 0)
    steps.append(_step(no, "residual", "取整尾差",
                       f"{capped} − {sum(allocations)} = {residual}", {
                           "capped_cents": capped,
                           "allocated_cents": sum(allocations),
                           "assigned_to": participants[owner_index]["staff_id"],
                       }, residual))

    per_person = []
    for i, person in enumerate(participants):
        amount = allocations[i] + (residual if i == owner_index else 0)
        per_person.append({
            "staff_id": person["staff_id"],
            "role": person["role"],
            "amount_cents": amount,
        })

    return {
        "match": match,
        "steps": steps,
        "result": {"per_person": per_person, "total_cents": capped},
    }


def generate_trace(inputs: dict[str, Any], rule_rows: list[dict[str, Any]],
                   rules_table_name: str, version_number: str,
                   effective_from: str, effective_to: str) -> dict[str, Any]:
    """Build a self-contained trace whose version embeds the rule rows used.

    Inputs are projected onto INPUT_FIELDS: any unknown key (e.g. an injected
    contact field) is rejected, so no personal data beyond participants can
    enter a trace.
    """
    unknown = set(inputs) - set(INPUT_FIELDS)
    if unknown:
        raise ValueError("unexpected input keys (privacy guard): " + ", ".join(sorted(unknown)))
    errors = validate_inputs(inputs)
    if errors:
        raise ValueError("invalid inputs: " + "; ".join(errors))
    derived = compute(inputs, rule_rows)
    version = {
        "rules_table_name": rules_table_name,
        "version_number": version_number,
        "effective_from": effective_from,
        "effective_to": effective_to,
        "content_hash": content_hash(rule_rows),
        "rule_rows": copy.deepcopy(rule_rows),
    }
    return {
        "engine_version": ENGINE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "inputs": copy.deepcopy(inputs),
        "version": version,
        "match": derived["match"],
        "steps": derived["steps"],
        "result": derived["result"],
    }


def validate_inputs(inputs: dict[str, Any]) -> list[str]:
    errors = []
    for field in INPUT_FIELDS:
        if field not in inputs:
            errors.append(f"missing input field: {field}")
    if errors:
        return errors
    int_fields = (
        "actual_amount_received_cents", "lease_term_months", "discount_rate_bp",
        "cumulative_amount_prior_month_cents", "total_accrued_under_contract_cents",
    )
    for field in int_fields:
        if field in inputs:
            value = inputs[field]
            if not isinstance(value, int) or isinstance(value, bool):
                errors.append(f"{field} must be an integer (cents/bp), got {type(value).__name__}")
            elif value < 0:
                errors.append(f"{field} must be non-negative")
    for item in inputs.get("excluded_payments", []):
        if "amount_cents" in item:
            value = item["amount_cents"]
            if not isinstance(value, int) or isinstance(value, bool):
                errors.append(f"excluded payment amount_cents must be integer, got {type(value).__name__}")
    if not isinstance(inputs["participants"], list) or not inputs["participants"]:
        errors.append("participants must be a non-empty list")
    else:
        for person in inputs["participants"]:
            if set(person.keys()) != {"staff_id", "role"}:
                errors.append("participant must contain exactly staff_id and role")
            if person.get("role") not in ROLE_WEIGHT_FIELDS:
                errors.append(f"unknown participant role: {person.get('role')}")
    for item in inputs["excluded_payments"]:
        if set(item.keys()) != {"reason", "amount_cents"}:
            errors.append("excluded payment must contain exactly reason and amount_cents")
    return errors


def find_forbidden_keys(obj: Any, path: str = "") -> list[str]:
    """Recursively detect exact personal-data key names anywhere in a trace."""
    found = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in FORBIDDEN_KEYS:
                found.append(f"{path}.{key}" if path else str(key))
            found.extend(find_forbidden_keys(value, f"{path}.{key}" if path else str(key)))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            found.extend(find_forbidden_keys(value, f"{path}[{i}]"))
    return found
