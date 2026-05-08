#!/usr/bin/env python3
"""
Summarize and rank AWS Compute Optimizer recommendations.

Reads a simplified Compute Optimizer export (or a synthesized list of
recommendations) and emits a ranked summary by savings impact, grouped by
finding type. Used to feed Right-size moves into modernization_recommender.py.

INPUT SCHEMA:
{
  "account_id": "123456789012",
  "recommendations": [
    {
      "resource_type": "ec2|ebs|asg|lambda|rds|fargate-service",
      "resource_id": "i-0abc123",
      "resource_name": "web-tier-prod",        // optional friendly name
      "current_type": "m5.2xlarge",
      "recommended_type": "m6g.large",
      "finding": "over-provisioned|under-provisioned|optimized",
      "estimated_monthly_savings_usd": 320,
      "performance_risk": "low|medium|high",   // risk of switching to recommendation
      "graviton_step": true                    // is the recommendation a Graviton move?
    }
  ]
}

USAGE:
  python cost_optimizer_summary.py --input co_export.json --pretty
  python cost_optimizer_summary.py --input co_export.json --top 20

The real Compute Optimizer JSON export from AWS has a different shape; this
script consumes a simplified normalized form. Map AWS export → this schema
upstream (e.g., via a simple jq filter or a thin pre-processor).
"""

import argparse
import json
import sys
from collections import defaultdict
from typing import Any, Dict, List


def summarize(payload: Dict[str, Any], top_n: int) -> Dict[str, Any]:
    recs = payload.get("recommendations", [])
    over = [r for r in recs if r.get("finding") == "over-provisioned"]
    under = [r for r in recs if r.get("finding") == "under-provisioned"]
    optimized = [r for r in recs if r.get("finding") == "optimized"]
    graviton_steps = [r for r in recs if r.get("graviton_step")]

    total_savings = sum(r.get("estimated_monthly_savings_usd", 0) or 0 for r in recs)
    over_savings = sum(r.get("estimated_monthly_savings_usd", 0) or 0 for r in over)
    graviton_savings = sum(r.get("estimated_monthly_savings_usd", 0) or 0 for r in graviton_steps)

    # Rank by savings desc, then by low performance risk
    risk_rank = {"low": 0, "medium": 1, "high": 2}

    def _rank_key(r: Dict[str, Any]):
        return (
            -(r.get("estimated_monthly_savings_usd", 0) or 0),
            risk_rank.get(r.get("performance_risk"), 1),
        )

    ranked = sorted(recs, key=_rank_key)

    by_type: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"count": 0, "savings_usd": 0})
    for r in recs:
        rt = r.get("resource_type", "unknown")
        by_type[rt]["count"] += 1
        by_type[rt]["savings_usd"] += r.get("estimated_monthly_savings_usd", 0) or 0

    return {
        "account_id": payload.get("account_id", "(unspecified)"),
        "summary": {
            "total_recommendations": len(recs),
            "over_provisioned_count": len(over),
            "under_provisioned_count": len(under),
            "optimized_count": len(optimized),
            "graviton_step_count": len(graviton_steps),
            "estimated_monthly_savings_usd_total": round(total_savings, 2),
            "estimated_monthly_savings_usd_from_overprovisioned": round(over_savings, 2),
            "estimated_monthly_savings_usd_from_graviton": round(graviton_savings, 2),
            "estimated_annual_savings_usd": round(total_savings * 12, 2),
        },
        "by_resource_type": {
            rt: {"count": v["count"], "monthly_savings_usd": round(v["savings_usd"], 2)}
            for rt, v in sorted(by_type.items(), key=lambda kv: -kv[1]["savings_usd"])
        },
        "top_recommendations": ranked[:top_n],
        "notes": [
            "Process under-provisioned findings BEFORE Replatform/Refactor — don't carry under-sizing forward.",
            "Graviton steps are usually free wins; prioritize unless workload has x86-only deps.",
            "High performance_risk items need load-test validation before applying.",
            "Right-size monthly savings under $50 individually rarely justify the change effort — bundle them.",
        ],
        "next_step_hint": (
            "For each top recommendation: feed resource attributes into "
            "modernization_recommender.py with compute_optimizer_finding=over-provisioned "
            "and compute_optimizer_savings_usd_per_month set."
        ),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="Path to Compute Optimizer summary JSON (or omit for stdin)")
    ap.add_argument("--top", type=int, default=10, help="Number of top recommendations to surface (default 10)")
    ap.add_argument("--pretty", action="store_true", help="Pretty-print output")
    args = ap.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            payload = json.load(f)
    else:
        payload = json.load(sys.stdin)

    out = summarize(payload, args.top)
    print(json.dumps(out, indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
