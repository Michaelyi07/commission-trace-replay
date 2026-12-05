# -*- coding: utf-8 -*-
"""Tests mapped one-to-one to the order's acceptance criteria.

AC1: replay over 20 fictional samples, all matched.
AC2: tampering a segment amount -> replay reports the divergent step.
AC3: render_trace_text output equals the README golden block line by line.
Extra: schema validity and personal-data privacy guard.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from src.model import find_forbidden_keys, validate_inputs
from src.render import render_trace_text
from src.replay import replay
from src.rules import trace_for_inputs
from src.schema_check import load_schema, validate_trace

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = json.loads((ROOT / "fixtures" / "samples.json").read_text(encoding="utf-8"))


def _traces():
    return [trace_for_inputs(s["inputs"]) for s in SAMPLES]


# --- AC1 -------------------------------------------------------------------
def test_ac1_twenty_samples_replay_all_matched():
    assert len(SAMPLES) == 20
    traces = _traces()
    results = [replay(t) for t in traces]
    failed = [s["id"] for s, r in zip(SAMPLES, results) if not r["matched"]]
    assert failed == [], f"samples failed replay: {failed}"
    for t in traces:
        assert sum(p["amount_cents"] for p in t["result"]["per_person"]) == t["result"]["total_cents"]


def test_ac1_independent_hand_calculations():
    """Hand-computed expectations independent of compute() (anti self-proof)."""
    by_id = {s["id"]: s for s in SAMPLES}
    # S01: base 400000, tier1 400000@300bp=12000, no discount, cap rooms large.
    t01 = trace_for_inputs(by_id["S01"]["inputs"])
    assert t01["result"]["total_cents"] == 12000
    # S03: base 4200000; 1000000@350=35000, 2000000@550=110000,
    #      1200000@750=90000 -> 235000, no discount/cap.
    t03 = trace_for_inputs(by_id["S03"]["inputs"])
    assert t03["result"]["total_cents"] == 35000 + 110000 + 90000
    # S11: base 2500000; 800000@400=32000, 1700000@600=102000 -> 134000;
    #      month cap remaining 200000-195000=5000 -> capped 5000.
    t11 = trace_for_inputs(by_id["S11"]["inputs"])
    assert t11["result"]["total_cents"] == 5000
    # S16: base 2000000-100000-50000-25000=1825000;
    #      500000@300=15000, 1325000@500=66250 -> 81250;
    #      discount 500bp -> 81250*9500//10000=77187 (floor); cap large.
    t16 = trace_for_inputs(by_id["S16"]["inputs"])
    assert t16["result"]["total_cents"] == 81250 * 9500 // 10000 == 77187


def test_ac1_rules_space_coverage():
    traces = _traces()
    hit_codes = {t["match"]["hit_rule_code"] for t in traces}
    assert len(hit_codes) >= 5, hit_codes
    kind_sets = [{s["kind"] for s in t["steps"]} for t in traces]
    assert any("tier_segment" in k for k in kind_sets)
    assert any("discount" in k for k in kind_sets)
    assert any("cap" in k for k in kind_sets)
    assert any("allocation" in k for k in kind_sets)
    assert any("residual" in k for k in kind_sets)
    seg_counts = {sum(1 for s in t["steps"] if s["kind"] == "tier_segment") for t in traces}
    assert 1 in seg_counts and 2 in seg_counts and 3 in seg_counts


# --- AC2 -------------------------------------------------------------------
def test_ac2_tamper_segment_amount_reports_divergent_step():
    base = trace_for_inputs(SAMPLES[1]["inputs"])  # S02 has two tier segments
    seg_steps = [s for s in base["steps"] if s["kind"] == "tier_segment"]
    assert len(seg_steps) == 2
    for target in seg_steps:
        tampered = copy.deepcopy(base)
        pos = next(i for i, s in enumerate(tampered["steps"])
                   if s["step_no"] == target["step_no"])
        expected_actual = tampered["steps"][pos]["output_cents"] + 12345
        tampered["steps"][pos]["output_cents"] = expected_actual
        report = replay(tampered)
        assert report["matched"] is False
        div = report["first_divergence"]
        assert div["location"] == f"steps[{pos + 1}].output_cents", div
        assert target["label"] in div["message"], div
        assert f"第{target['step_no']}步" in div["message"], div
        assert div["expected"] == target["output_cents"]
        assert div["actual"] == expected_actual


def test_ac2_tamper_first_and_result_and_hash():
    base = trace_for_inputs(SAMPLES[1]["inputs"])
    # first step (base amount)
    t1 = copy.deepcopy(base)
    t1["steps"][0]["output_cents"] += 1
    r1 = replay(t1)
    assert r1["first_divergence"]["location"] == "steps[1].output_cents"
    # result-only tamper
    t2 = copy.deepcopy(base)
    t2["result"]["total_cents"] += 7
    r2 = replay(t2)
    assert r2["first_divergence"]["location"] == "result"
    # version content_hash tamper
    t3 = copy.deepcopy(base)
    t3["version"]["content_hash"] = "0" * 64
    r3 = replay(t3)
    assert r3["first_divergence"]["location"] == "version.content_hash"


# --- AC3 -------------------------------------------------------------------
def _readme_golden_lines() -> list[str]:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(r"<!-- GOLDEN_START -->\n(.*?)\n<!-- GOLDEN_END -->", text, re.S)
    assert m is not None, "README golden block markers not found"
    return m.group(1).splitlines()


def test_ac2_tamper_every_compared_step_field():
    """All compared fields must be enforced; removing any comparison goes red."""
    fields = ("step_no", "kind", "label", "formula", "input", "output_cents")
    base = trace_for_inputs(SAMPLES[1]["inputs"])
    for field in fields:
        t = copy.deepcopy(base)
        cur = t["steps"][2][field]
        if isinstance(cur, int):
            new = cur + 1
        elif isinstance(cur, str):
            new = cur + "-tampered"
        else:
            new = {"tampered": True}
        t["steps"][2][field] = new
        report = replay(t)
        assert report["matched"] is False, field
        assert report["first_divergence"]["location"] == f"steps[3].{field}", field


def test_ac2_unknown_input_key_and_float_are_rejected():
    base = trace_for_inputs(SAMPLES[1]["inputs"])
    t = copy.deepcopy(base)
    t["inputs"]["finance_contact"] = "extra-person"
    assert replay(t)["first_divergence"]["location"] == "inputs.unknown_keys"
    t2 = copy.deepcopy(base)
    t2["inputs"]["actual_amount_received_cents"] = 1200000.0
    assert replay(t2)["first_divergence"]["location"] == "inputs.validation"


def test_privacy_generator_rejects_unknown_input_key():
    s = copy.deepcopy(SAMPLES[1]["inputs"])
    s["sales_manager_name"] = "someone-not-a-participant"
    with pytest.raises(ValueError, match="privacy guard"):
        trace_for_inputs(s)
    s2 = copy.deepcopy(SAMPLES[1]["inputs"])
    s2["actual_amount_received_cents"] = 1200000.5
    with pytest.raises(ValueError, match="must be an integer"):
        trace_for_inputs(s2)


def test_replay_effective_period_and_step_no():
    base = trace_for_inputs(SAMPLES[1]["inputs"])
    t = copy.deepcopy(base)
    t["version"]["effective_to"] = "2020-01-01"
    assert replay(t)["first_divergence"]["location"] == "version.effective_period"
    t2 = copy.deepcopy(base)
    t2["steps"][1]["step_no"] = 99
    assert replay(t2)["first_divergence"]["location"] == "steps[2].step_no"


def test_ac3_render_matches_readme_line_by_line():
    golden_trace = trace_for_inputs(SAMPLES[1]["inputs"])
    rendered = render_trace_text(golden_trace).splitlines()
    expected = _readme_golden_lines()
    assert len(rendered) == len(expected), (len(rendered), len(expected))
    mismatches = [(i + 1, e, a) for i, (e, a) in enumerate(zip(expected, rendered)) if e != a]
    assert mismatches == [], f"line mismatches: {mismatches[:3]}"


def test_ac3_one_line_per_step():
    golden_trace = trace_for_inputs(SAMPLES[1]["inputs"])
    lines = render_trace_text(golden_trace).splitlines()
    n = len(golden_trace["steps"])
    step_lines = [ln for ln in lines if re.match(r"^第\d+步 ", ln)]
    assert len(step_lines) == n


# --- extra guards ----------------------------------------------------------
def test_all_traces_conform_to_schema():
    schema = load_schema()
    for s, t in zip(SAMPLES, _traces()):
        assert validate_trace(t, schema) == [], s["id"]
        assert validate_inputs(t["inputs"]) == [], s["id"]


def test_no_personal_information_beyond_participants():
    for s, t in zip(SAMPLES, _traces()):
        assert find_forbidden_keys(t) == [], s["id"]
        allowed = {p["staff_id"] for p in t["inputs"]["participants"]}
        for person in t["result"]["per_person"]:
            assert person["staff_id"] in allowed


def test_money_is_integer_cents_no_floats():
    for t in _traces():
        assert isinstance(t["result"]["total_cents"], int)
        for step in t["steps"]:
            assert isinstance(step["output_cents"], int)
        for person in t["result"]["per_person"]:
            assert isinstance(person["amount_cents"], int)


@pytest.mark.parametrize("sample", SAMPLES, ids=[s["id"] for s in SAMPLES])
def test_replay_each_sample(sample):
    assert replay(trace_for_inputs(sample["inputs"]))["matched"] is True
