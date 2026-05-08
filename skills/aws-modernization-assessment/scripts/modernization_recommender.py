#!/usr/bin/env python3
"""
Recommend an AWS modernization move (Right-size / Replatform / Repurchase / Refactor / Retire)
for a workload already running on AWS.

Reads workload JSON from --input or stdin and writes a JSON recommendation
to stdout. Output: top move + alternatives + per-move scores + rationale.

INPUT SCHEMA (all fields optional; unknowns are treated as null):
{
  "name": "Customer Portal",
  "current_aws_services": ["ec2", "rds-postgres-self-managed"],
  "deployment_target": "ec2|fargate|lambda|ec2-with-ecs|ec2-with-eks|app-runner|...",
  "active_users_90d": 12500,
  "compute_optimizer_finding": "over-provisioned|under-provisioned|optimized|insufficient-data",
  "compute_optimizer_savings_usd_per_month": 1800,
  "tech_debt_score": 6,                 // 0-10, see tech_debt_scorer.py
  "graviton_eligible": true,
  "graviton_adopted": false,
  "self_managed_components": ["postgresql", "redis"],
  "managed_equivalents_available": ["rds-postgres", "elasticache-redis"],
  "saas_replacement_available": false,
  "annual_aws_cost_usd": 86000,
  "change_frequency": "none|low|medium|high",
  "business_criticality": "low|medium|high|critical",
  "well_architected_high_risks": 3,     // count of high-risk items from WA Tool review
  "cloud_native_benefit": "low|medium|high",
  "team_capacity_for_refactor": true,
  "on_sunset_path_within_12mo": false   // is the workload going to be retired in <1yr?
}

USAGE:
  python modernization_recommender.py --input workload.json --pretty
  cat workload.json | python modernization_recommender.py
"""

import argparse
import json
import sys
from typing import Any, Dict, List, Tuple


MOVES = ["retire", "right-size", "replatform", "repurchase", "refactor"]


def score_workload(w: Dict[str, Any]) -> Tuple[Dict[str, float], Dict[str, List[str]]]:
    scores = {m: 0.0 for m in MOVES}
    why: Dict[str, List[str]] = {m: [] for m in MOVES}

    # ---- Retire ----
    users = w.get("active_users_90d")
    if users is not None and users == 0:
        scores["retire"] += 9
        why["retire"].append("zero active users in last 90 days")
    if w.get("on_sunset_path_within_12mo") is True:
        scores["retire"] += 4
        why["retire"].append("workload already on retirement roadmap within 12 months")
    if w.get("business_criticality") == "low" and users is not None and users < 10:
        scores["retire"] += 2
        why["retire"].append("low criticality + near-zero usage")

    # If the workload is on a sunset path, dampen all modernization investment
    sunset_dampening = 0.5 if w.get("on_sunset_path_within_12mo") else 1.0

    # ---- Right-size ----
    co_finding = w.get("compute_optimizer_finding")
    if co_finding == "over-provisioned":
        scores["right-size"] += 6 * sunset_dampening
        why["right-size"].append("Compute Optimizer: over-provisioned")
        savings = w.get("compute_optimizer_savings_usd_per_month") or 0
        if savings >= 500:
            scores["right-size"] += 2
            why["right-size"].append(f"projected savings ~${savings}/month is material")
    if w.get("graviton_eligible") and not w.get("graviton_adopted"):
        scores["right-size"] += 3 * sunset_dampening
        why["right-size"].append("Graviton-eligible but not adopted — easy 20% compute savings")

    # ---- Replatform ----
    self_managed = w.get("self_managed_components") or []
    matches = w.get("managed_equivalents_available") or []
    if self_managed and matches:
        scores["replatform"] += min(2 + 2 * len(matches), 8) * sunset_dampening
        why["replatform"].append(
            f"managed equivalents available for: {', '.join(matches)}"
        )
    if w.get("deployment_target") in {"ec2", "ec2-with-ecs"} and "fargate" not in (w.get("deployment_target") or ""):
        if not w.get("on_sunset_path_within_12mo"):
            scores["replatform"] += 2
            why["replatform"].append("EC2-based deployment — Fargate or App Runner often a fit")
    tech_debt = w.get("tech_debt_score") or 0
    if tech_debt >= 5:
        scores["replatform"] += 2 * sunset_dampening
        why["replatform"].append(f"tech-debt score {tech_debt}/10 — modernization required regardless")

    # ---- Repurchase ----
    if w.get("saas_replacement_available") is True and w.get("business_criticality") in {"low", "medium"}:
        scores["repurchase"] += 6 * sunset_dampening
        why["repurchase"].append("SaaS replacement available + non-critical workload")
    # Self-hosted commodities → managed AWS services
    commodity = {"jenkins", "elk", "kafka", "prometheus", "grafana", "airflow", "mongodb"}
    if any(c in (w.get("self_managed_components") or []) for c in commodity):
        scores["repurchase"] += 4 * sunset_dampening
        why["repurchase"].append("self-hosted commodity service — managed equivalent likely cheaper to operate")

    # ---- Refactor ----
    if w.get("change_frequency") == "high" and w.get("cloud_native_benefit") == "high":
        scores["refactor"] += 5 * sunset_dampening
        why["refactor"].append("high change frequency + high cloud-native benefit")
    if (w.get("well_architected_high_risks") or 0) >= 3:
        scores["refactor"] += 3 * sunset_dampening
        why["refactor"].append(
            f"{w.get('well_architected_high_risks')} high-risk items in Well-Architected review"
        )
    if not w.get("team_capacity_for_refactor", True):
        scores["refactor"] -= 4
        why["refactor"].append("team capacity for refactor is constrained — defer")
    if w.get("business_criticality") == "critical" and w.get("change_frequency") == "high":
        scores["refactor"] += 2 * sunset_dampening
        why["refactor"].append("critical workload that changes often justifies investment")

    # ---- Default: prefer Right-size if nothing else scores high ----
    return scores, why


def recommend(workload: Dict[str, Any]) -> Dict[str, Any]:
    scores, why = score_workload(workload)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top, top_score = ranked[0]
    second, second_score = ranked[1]

    margin = top_score - second_score
    if margin < 1.5:
        confidence = "low"
    elif margin < 3:
        confidence = "medium"
    else:
        confidence = "high"

    if top_score <= 0:
        top = "right-size"
        why["right-size"].append("no strong signals — default to Right-size + revisit in 6 months")
        confidence = "low"

    return {
        "workload": workload.get("name", "(unnamed)"),
        "recommendation": top,
        "confidence": confidence,
        "score_margin_over_second": round(margin, 2),
        "alternatives": [m for m, _ in ranked[1:4] if scores[m] > 0],
        "scores": {m: round(s, 2) for m, s in ranked},
        "rationale": {m: why[m] for m in MOVES if why[m]},
        "next_step_hint": _next_step_hint(top),
    }


def _next_step_hint(move: str) -> str:
    hints = {
        "retire": "Confirm with business owner; archive data; update CMDB / tagging.",
        "right-size": "Hand off to aws-billing-and-cost-management for Compute Optimizer-driven changes; aws-cdk for IaC update.",
        "replatform": "Hand off to aws-containers (for Fargate) or aws-cdk (for managed-service swap). Plan phased rollout (phased_rollout.md).",
        "repurchase": "Evaluate the managed/SaaS replacement; plan data migration; loop in procurement on contract terms.",
        "refactor": "Hand off to aws-serverless / aws-amplify / aws-transform / aws-containers depending on target. Set 12-month roadmap commitment.",
    }
    return hints.get(move, "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="Path to workload JSON (or omit to read stdin)")
    ap.add_argument("--pretty", action="store_true", help="Pretty-print output")
    args = ap.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            workload = json.load(f)
    else:
        workload = json.load(sys.stdin)

    result = recommend(workload)
    print(json.dumps(result, indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
