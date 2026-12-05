# -*- coding: utf-8 -*-
"""Replay: re-derive every step from inputs + embedded rule rows and compare.

Reports the FIRST divergent step (step_no, label, expected vs actual).
"""
from __future__ import annotations

from .model import INPUT_FIELDS, compute, content_hash, validate_inputs

COMPARED_STEP_FIELDS = ("step_no", "kind", "label", "formula", "input", "output_cents")


def replay(trace: dict) -> dict:
    """Return a report dict; ``matched`` is True only if every field agrees."""
    inputs = trace["inputs"]
    unknown = set(inputs) - set(INPUT_FIELDS)
    if unknown:
        return _report(False, "inputs.unknown_keys",
                       "输入含白名单之外的字段（隐私闸）",
                       sorted(INPUT_FIELDS), sorted(unknown))
    input_errors = validate_inputs(inputs)
    if input_errors:
        return _report(False, "inputs.validation", "输入校验失败",
                       [], input_errors)

    version = trace["version"]
    rows = version["rule_rows"]
    expected_hash = content_hash(rows)
    if version["content_hash"] != expected_hash:
        return _report(False, "version.content_hash",
                       "规则表 content_hash 与嵌入的规则行不一致",
                       expected_hash, version["content_hash"])
    receipt = inputs["receipt_date"]
    if not (version["effective_from"] <= receipt <= version["effective_to"]):
        return _report(False, "version.effective_period",
                       "到账日不在规则版本生效区间内",
                       f"{version['effective_from']}..{version['effective_to']}", receipt)

    derived = compute(inputs, rows)
    if derived["match"] != trace["match"]:
        return _report(False, "match", "命中规则与重算结果不一致",
                       derived["match"], trace["match"])

    expected_steps = derived["steps"]
    actual_steps = trace["steps"]
    if len(expected_steps) != len(actual_steps):
        return _report(False, "steps.length", "步骤数量不一致",
                       len(expected_steps), len(actual_steps))
    for i, (exp, act) in enumerate(zip(expected_steps, actual_steps), start=1):
        for field in COMPARED_STEP_FIELDS:
            if exp[field] != act[field]:
                return _report(
                    False, f"steps[{i}].{field}",
                    f"第{i}步（{exp['label']}）字段 {field} 与重算不一致",
                    exp[field], act[field])
    if derived["result"] != trace["result"]:
        return _report(False, "result", "结果金额与重算不一致",
                       derived["result"], trace["result"])
    return {
        "matched": True,
        "first_divergence": None,
        "steps_checked": len(actual_steps),
        "total_cents": trace["result"]["total_cents"],
    }


def _report(matched: bool, location: str, message: str, expected, actual) -> dict:
    return {
        "matched": matched,
        "first_divergence": {
            "location": location,
            "message": message,
            "expected": expected,
            "actual": actual,
        },
        "steps_checked": None,
        "total_cents": None,
    }
