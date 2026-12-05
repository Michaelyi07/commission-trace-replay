# -*- coding: utf-8 -*-
"""verify_gates.py — per-AC verification gates (pytest-subset mode).

每条 AC 跑一个聚焦 pytest 子集，报告真实 pytest summary 行；exit 0 仅当全过。
GATES 表按本单验收标准填（AC 描述 -> 测试节点名列表）。
"""
from __future__ import annotations

import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PY = sys.executable
TEST_FILE = "tests/test_commission_trace.py"
GATES = [
    ("AC1 对 20 个虚构计算样例执行 replay，结果全部一致", [
        "test_ac1_twenty_samples_replay_all_matched",
        "test_ac1_independent_hand_calculations",
        "test_ac1_rules_space_coverage",
        "test_replay_each_sample",
    ]),
    ("AC2 篡改 trace 中一个段金额后 replay 报告出差异步骤", [
        "test_ac2_tamper_segment_amount_reports_divergent_step",
        "test_ac2_tamper_first_and_result_and_hash",
        "test_ac2_tamper_every_compared_step_field",
        "test_ac2_unknown_input_key_and_float_are_rejected",
        "test_replay_effective_period_and_step_no",
    ]),
    ("AC3 render_trace_text 输出与 README 样例文本逐行一致", [
        "test_ac3_render_matches_readme_line_by_line",
        "test_ac3_one_line_per_step",
    ]),
    ("EXTRA schema 合规 / 隐私 / 整数分", [
        "test_all_traces_conform_to_schema",
        "test_no_personal_information_beyond_participants",
        "test_privacy_generator_rejects_unknown_input_key",
        "test_money_is_integer_cents_no_floats",
    ]),
]


def main() -> None:
    ok_all = True
    for name, tests in GATES:
        nodeids = [f"{TEST_FILE}::{t}" for t in tests]
        r = subprocess.run([PY, "-m", "pytest", "-q", "--tb=short", *nodeids],
                           capture_output=True, text=True)
        lines = (r.stdout or "").strip().splitlines()
        summary = lines[-1] if lines else "(no output)"
        ok = r.returncode == 0
        ok_all = ok_all and ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}\n       {summary}")
    print("=" * 60)
    print("ALL GATES:", "PASS" if ok_all else "FAIL")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
