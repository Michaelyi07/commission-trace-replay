# -*- coding: utf-8 -*-
"""Fixture commission rule table (stand-in for the rule-table service).

Integration point: in production these rows come from the commission-rules
service; here they are local fixtures. The exact rows used are embedded in
each trace's ``version.rule_rows`` so replay is self-contained.
"""
from __future__ import annotations

from .model import generate_trace

RULES_TABLE_NAME = "commission_rules_s6_fixture"
VERSION_NUMBER = "2026.11-a"
EFFECTIVE_FROM = "2026-01-01"
EFFECTIVE_TO = "2026-12-31"

RULE_ROWS = [
    {
        "code": "R-NEW-SILVER-BOOTH",
        "summary": "新签·银卡·标准展位：前 50 万分 3%，超出 5%，封顶 25 万分",
        "transaction_type": "new",
        "membership_tier": "silver",
        "space_type": "booth",
        "lead_source": "*",
        "min_lease_term_months": 1,
        "max_lease_term_months": None,
        "tiers": [
            {"up_to_cents": 500000, "rate_bp": 300},
            {"up_to_cents": None, "rate_bp": 500},
        ],
        "cap_cents": 250000,
        "monthly_cap_cents": 180000,
        "allocation_bp": {"owner": 8000, "assist": 2000},
    },
    {
        "code": "R-NEW-PLATINUM-SUITE",
        "summary": "新签·铂金·精品套间：三段阶梯 3.5%/5.5%/7.5%，封顶 60 万分",
        "transaction_type": "new",
        "membership_tier": "platinum",
        "space_type": "suite",
        "lead_source": "*",
        "min_lease_term_months": 6,
        "max_lease_term_months": None,
        "tiers": [
            {"up_to_cents": 1000000, "rate_bp": 350},
            {"up_to_cents": 3000000, "rate_bp": 550},
            {"up_to_cents": None, "rate_bp": 750},
        ],
        "cap_cents": 600000,
        "monthly_cap_cents": 500000,
        "allocation_bp": {"owner": 6000, "assist": 4000},
    },
    {
        "code": "R-RENEW-GOLD-OFFICE",
        "summary": "续约·金卡·办公空间：前 80 万分 4%，超出 6%，封顶 30 万分",
        "transaction_type": "renewal",
        "membership_tier": "gold",
        "space_type": "office",
        "lead_source": "*",
        "min_lease_term_months": 12,
        "max_lease_term_months": None,
        "tiers": [
            {"up_to_cents": 800000, "rate_bp": 400},
            {"up_to_cents": None, "rate_bp": 600},
        ],
        "cap_cents": 300000,
        "monthly_cap_cents": 200000,
        "allocation_bp": {"owner": 7000, "assist": 3000},
    },
    {
        "code": "R-RENEW-REFERRAL-SUITE",
        "summary": "续约·铂金·精品套间·转介绍：5%/7%，五五分配",
        "transaction_type": "renewal",
        "membership_tier": "platinum",
        "space_type": "suite",
        "lead_source": "referral",
        "min_lease_term_months": 12,
        "max_lease_term_months": None,
        "tiers": [
            {"up_to_cents": 1000000, "rate_bp": 500},
            {"up_to_cents": None, "rate_bp": 700},
        ],
        "cap_cents": 450000,
        "monthly_cap_cents": 400000,
        "allocation_bp": {"owner": 5000, "assist": 5000},
    },
    {
        "code": "R-GENERIC-FALLBACK",
        "summary": "通用兜底：前 60 万分 2.5%，超出 4%，封顶 20 万分（七三分配）",
        "transaction_type": "*",
        "membership_tier": "*",
        "space_type": "*",
        "lead_source": "*",
        "min_lease_term_months": 1,
        "max_lease_term_months": None,
        "tiers": [
            {"up_to_cents": 600000, "rate_bp": 250},
            {"up_to_cents": None, "rate_bp": 400},
        ],
        "cap_cents": 200000,
        "monthly_cap_cents": 150000,
        "allocation_bp": {"owner": 7000, "assist": 3000},
    },
]


def trace_for_inputs(inputs: dict) -> dict:
    """Convenience wrapper used by the generator CLI and by tests."""
    return generate_trace(
        inputs, RULE_ROWS, RULES_TABLE_NAME, VERSION_NUMBER,
        EFFECTIVE_FROM, EFFECTIVE_TO,
    )
