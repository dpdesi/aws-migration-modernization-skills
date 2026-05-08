#!/usr/bin/env python3
"""
3-year TCO comparison: on-prem vs AWS target.

Reads JSON from --input or stdin and writes a TCO comparison to stdout. Models
year-1 migration cost + dual-running, then year 2-3 steady state. Produces
low / mid / high cases via discount-coverage assumptions.

INPUT SCHEMA:
{
  "workload_name": "Customer Portal",
  "onprem_annual_cost_usd": {
    "hardware": 35000,
    "storage": 8000,
    "network": 5000,
    "power_cooling_space": 12000,
    "software_licenses": 28000,
    "ops_headcount": 60000,
    "backup_dr": 6000,
    "downtime_cost": 4000
  },
  "aws_annual_cost_usd": {
    "compute": 22000,
    "storage": 4000,
    "database": 12000,
    "networking": 6000,
    "egress": 3000,
    "observability": 2000,
    "security": 1500,
    "backup_dr": 2500,
    "support": 3000
  },
  "migration_one_time_usd": {
    "discovery": 8000,
    "landing_zone_share": 15000,
    "labor": 60000,
    "training": 5000,
    "professional_services": 30000
  },
  "dual_running_months": 3,
  "savings_plan_coverage": {
    "low_case": 0.30,
    "mid_case": 0.65,
    "high_case": 0.85
  }
}

USAGE:
  python tco_compare.py --input tco_input.json --pretty
"""

import argparse
import json
import sys
from typing import Any, Dict


SP_DISCOUNT_RATE = 0.30  # average savings plan discount on covered compute (rough)


def total(d: Dict[str, float]) -> float:
    return sum(v for v in d.values() if isinstance(v, (int, float)))


def adjusted_aws_annual(aws: Dict[str, float], sp_coverage: float) -> float:
    """Apply Savings Plan discount to compute portion based on coverage."""
    base = total(aws)
    compute = aws.get("compute", 0)
    discount = compute * sp_coverage * SP_DISCOUNT_RATE
    return base - discount


def compute_tco(payload: Dict[str, Any]) -> Dict[str, Any]:
    onprem = payload.get("onprem_annual_cost_usd", {})
    aws = payload.get("aws_annual_cost_usd", {})
    migration = payload.get("migration_one_time_usd", {})
    dual_months = payload.get("dual_running_months", 3)
    sp = payload.get("savings_plan_coverage", {"low_case": 0.30, "mid_case": 0.65, "high_case": 0.85})

    onprem_annual = total(onprem)
    onprem_3yr = onprem_annual * 3
    migration_total = total(migration)

    cases = {}
    for case_name, coverage in sp.items():
        aws_annual = adjusted_aws_annual(aws, coverage)
        # Year 1: migration cost + dual-running cost (fraction of on-prem) + AWS for the year
        dual_running_cost = onprem_annual * (dual_months / 12)
        year1 = migration_total + dual_running_cost + aws_annual
        year2 = aws_annual
        year3 = aws_annual
        aws_3yr_total = year1 + year2 + year3

        delta_3yr = onprem_3yr - aws_3yr_total
        # Break-even month: cumulative AWS cost crosses cumulative on-prem cost
        breakeven_month = _breakeven_month(onprem_annual, aws_annual, migration_total, dual_months)

        cases[case_name] = {
            "savings_plan_coverage_pct": round(coverage * 100, 1),
            "aws_annual_steady_state_usd": round(aws_annual),
            "year_1_total_usd": round(year1),
            "year_2_total_usd": round(year2),
            "year_3_total_usd": round(year3),
            "aws_3yr_total_usd": round(aws_3yr_total),
            "savings_3yr_usd": round(delta_3yr),
            "savings_3yr_pct": round((delta_3yr / onprem_3yr) * 100, 1) if onprem_3yr else None,
            "break_even_month": breakeven_month,
        }

    return {
        "workload": payload.get("workload_name", "(unnamed)"),
        "onprem": {
            "annual_usd": round(onprem_annual),
            "three_year_usd": round(onprem_3yr),
            "breakdown": {k: round(v) for k, v in onprem.items()},
        },
        "migration_one_time_usd": round(migration_total),
        "dual_running_months": dual_months,
        "cases": cases,
        "headline_mid_case_3yr_savings": cases.get("mid_case", {}).get("savings_3yr_usd"),
        "notes": [
            "Year 1 includes migration + dual-running. Steady state begins Year 2.",
            "Always present all three cases — leading with low-case alone undermines credibility.",
            "Egress and NAT data-processing are common surprise overruns; confirm with VPC endpoint plan.",
        ],
    }


def _breakeven_month(onprem_annual: float, aws_annual: float, migration: float, dual_months: int) -> int | None:
    """Month at which cumulative AWS cost equals cumulative on-prem cost (post-migration start).

    Simplified: cumulative spend curves cross when ((aws_monthly - onprem_monthly) * months + migration + dual_overhead) <= 0.
    If AWS monthly > on-prem monthly, no break-even.
    """
    onprem_monthly = onprem_annual / 12
    aws_monthly = aws_annual / 12
    if aws_monthly >= onprem_monthly:
        return None
    dual_overhead = onprem_annual * (dual_months / 12)
    monthly_savings = onprem_monthly - aws_monthly
    months = (migration + dual_overhead) / monthly_savings
    return int(round(months))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="Path to TCO input JSON (or omit for stdin)")
    ap.add_argument("--pretty", action="store_true", help="Pretty-print output")
    args = ap.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            payload = json.load(f)
    else:
        payload = json.load(sys.stdin)

    result = compute_tco(payload)
    print(json.dumps(result, indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
