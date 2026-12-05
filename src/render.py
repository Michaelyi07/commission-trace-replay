# -*- coding: utf-8 -*-
"""Chinese-readable rendering. One line per step, deterministic."""
from __future__ import annotations

from .model import validate_inputs


def render_trace_text(trace: dict) -> str:
    """Return a Chinese explanation with exactly one line per trace step."""
    errs = validate_inputs(trace["inputs"])
    if errs:
        raise ValueError("invalid inputs: " + "; ".join(errs))
    version = trace["version"]
    match = trace["match"]
    lines = [
        f"提成计算说明｜回款 {trace['inputs']['payment_id']}｜规则表 {version['rules_table_name']} v{version['version_number']}｜引擎 {trace['engine_version']}",
        f"命中规则 {match['hit_rule_code']}：{match['hit_rule_summary']}",
    ]
    if match["non_hit_rows"]:
        lines.append("未命中：" + "；".join(
            f"{row['code']}（{row['reason']}）" for row in match["non_hit_rows"]))
    else:
        lines.append("未命中：无")
    for step in trace["steps"]:
        lines.append(
            f"第{step['step_no']}步 {step['label']}：{step['formula']}；input={_compact(step['input'])}；output={step['output_cents']}分"
        )
    persons = "；".join(
        f"{p['staff_id']}（{p['role']}）{p['amount_cents']}分"
        for p in trace["result"]["per_person"])
    lines.append(f"结果：{persons}；合计 {trace['result']['total_cents']}分")
    return "\n".join(lines)


def _compact(obj) -> str:
    """Compact JSON without spaces, preserving key order for stable snapshots."""
    import json
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
