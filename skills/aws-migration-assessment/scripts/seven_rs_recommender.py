#!/usr/bin/env python3
"""
Recommend an AWS 7Rs migration strategy for a single workload.

Reads a workload JSON from --input or stdin and writes a JSON recommendation
to stdout. The output includes the top R, alternatives, per-R scores, and a
short rationale string suitable for sharing with stakeholders.

This is a heuristic, not a verdict. Always confirm with the user.

INPUT SCHEMA (all fields optional; unknowns are treated as null and ignored):
{
  "name": "Customer Portal",
  "business_criticality": "low|medium|high|critical",
  "active_users_90d": 12500,
  "change_frequency": "none|low|medium|high",
  "language": "java|python|node|dotnet|...",
  "framework": "spring-boot-2|...",
  "datastore_type": "mysql|postgresql|oracle|sqlserver|mongodb|none|other",
  "datastore_self_managed": true,
  "deployment_target": "vm|container|bare-metal|mainframe|saas|serverless",
  "regulatory_constraints": ["hipaa", "pci", "data-residency-eu", ...],
  "saas_replacement_available": false,
  "managed_service_match": "rds-postgres|null",
  "license_lock_in": false,
  "annual_onprem_cost_usd": 142000,
  "time_pressure_months": 18,
  "vmware_native": false,
  "cloud_native_benefit": "low|medium|high"
}

USAGE:
  python seven_rs_recommender.py --input workload.json
  cat workload.json | python seven_rs_recommender.py
"""

import argparse
import json
import sys
from typing import Any, Dict, List, Tuple


# Each rule returns a score contribution and a rationale fragment.
# Scores are additive. Highest total wins.

R_NAMES = ["retire", "retain", "rehost", "relocate", "repurchase", "replatform", "refactor"]


def score_workload(w: Dict[str, Any]) -> Tuple[Dict[str, float], Dict[str, List[str]]]:
    """Compute per-R scores and rationale fragments."""
    scores = {r: 0.0 for r in R_NAMES}
    why: Dict[str, List[str]] = {r: [] for r in R_NAMES}

    # ---- Retire ----
    users = w.get("active_users_90d")
    if users is not None and users == 0:
        scores["retire"] += 8
        why["retire"].append("zero active users in last 90 days")
    crit = w.get("business_criticality")
    if crit == "low" and users is not None and users < 10:
        scores["retire"] += 3
        why["retire"].append("low criticality + near-zero usage")

    # ---- Retain ----
    regs = w.get("regulatory_constraints") or []
    blocking_regs = {"data-residency-no-aws-region", "gov-air-gapped"}
    if any(r in blocking_regs for r in regs):
        scores["retain"] += 9
        why["retain"].append("regulatory constraint AWS cannot satisfy")
    if w.get("deployment_target") == "mainframe" and w.get("change_frequency") == "none":
        scores["retain"] += 3
        why["retain"].append("legacy mainframe with no active development")
    if w.get("license_lock_in") is True:
        scores["retain"] += 2
        why["retain"].append("vendor lock-in limits cloud move")

    # ---- Rehost ----
    pressure = w.get("time_pressure_months")
    if pressure is not None and pressure <= 12:
        scores["rehost"] += 5
        why["rehost"].append(f"time pressure ({pressure} months) favors fastest path")
    if w.get("change_frequency") in ("none", "low"):
        scores["rehost"] += 3
        why["rehost"].append("low change frequency — refactor ROI is poor")
    if w.get("deployment_target") == "vm" and not w.get("managed_service_match"):
        scores["rehost"] += 2
        why["rehost"].append("VM workload with no obvious managed-service match")

    # ---- Relocate ----
    if w.get("vmware_native") is True:
        scores["relocate"] += 6
        why["relocate"].append("VMware-native — VMware Cloud on AWS preserves operations")
        if pressure is not None and pressure <= 18:
            scores["relocate"] += 2
            why["relocate"].append("time pressure with VMware estate")

    # ---- Repurchase ----
    if w.get("saas_replacement_available") is True:
        scores["repurchase"] += 7
        why["repurchase"].append("SaaS replacement exists")
        if crit in ("low", "medium"):
            scores["repurchase"] += 2
            why["repurchase"].append("non-critical workload — SaaS lock-in is acceptable")
    if w.get("datastore_self_managed") is True and w.get("datastore_type") in {
        "mysql",
        "postgresql",
        "oracle",
        "sqlserver",
        "mongodb",
        "redis",
    }:
        # Self-managed databases lean Replatform, but if the engine itself is being
        # replaced (Oracle → Aurora) it's also a Repurchase candidate.
        if w.get("datastore_type") == "oracle":
            scores["repurchase"] += 2
            why["repurchase"].append(
                "Oracle DB is a candidate to replace with Aurora (license cost)"
            )

    # ---- Replatform ----
    if w.get("managed_service_match"):
        scores["replatform"] += 5
        why["replatform"].append(
            f"managed-service match available ({w['managed_service_match']})"
        )
    if w.get("datastore_self_managed") is True and w.get("datastore_type") in {
        "mysql",
        "postgresql",
        "redis",
    }:
        scores["replatform"] += 3
        why["replatform"].append("self-managed DB has clean RDS/ElastiCache equivalent")
    if w.get("deployment_target") == "container":
        scores["replatform"] += 2
        why["replatform"].append("already containerized — Fargate move is straightforward")

    # ---- Refactor ----
    if w.get("change_frequency") == "high":
        scores["refactor"] += 4
        why["refactor"].append("high change frequency — cloud-native agility matters")
    if w.get("cloud_native_benefit") == "high":
        scores["refactor"] += 4
        why["refactor"].append("strong expected cloud-native benefit (scale-to-zero / global / ML)")
    if crit == "critical" and w.get("change_frequency") == "high":
        scores["refactor"] += 2
        why["refactor"].append("critical workload that changes often justifies investment")
    # Penalty: refactor under time pressure is risky
    if pressure is not None and pressure <= 9:
        scores["refactor"] -= 4
        why["refactor"].append(f"time pressure ({pressure} months) makes refactor risky")

    # ---- Catch-all default: nudge Rehost slightly so it wins ties for VM workloads ----
    if w.get("deployment_target") == "vm":
        scores["rehost"] += 0.5

    return scores, why


def recommend(workload: Dict[str, Any]) -> Dict[str, Any]:
    scores, why = score_workload(workload)

    # Sort by score descending
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top_r, top_score = ranked[0]
    second_r, second_score = ranked[1]

    confidence = "high"
    margin = top_score - second_score
    if margin < 1.5:
        confidence = "low"
    elif margin < 3:
        confidence = "medium"

    # If top score is non-positive, fall back to Rehost as the safe default
    if top_score <= 0:
        top_r = "rehost"
        why["rehost"].append("no strong signals — default to Rehost as safe baseline")
        confidence = "low"

    return {
        "workload": workload.get("name", "(unnamed)"),
        "recommendation": top_r,
        "confidence": confidence,
        "score_margin_over_second": round(margin, 2),
        "alternatives": [r for r, _ in ranked[1:4] if scores[r] > 0],
        "scores": {r: round(s, 2) for r, s in ranked},
        "rationale": {r: why[r] for r in R_NAMES if why[r]},
        "next_step_hint": _next_step_hint(top_r, workload),
    }


def _next_step_hint(r: str, w: Dict[str, Any]) -> str:
    hints = {
        "retire": "Confirm with business owner; archive data per retention policy.",
        "retain": "Set re-assessment date 12–24 months out; document blocker.",
        "rehost": "Hand off to AWS MGN flow (aws-migration-rehost when available, else AWS MGN docs).",
        "relocate": "Hand off to VMware Cloud on AWS migration flow.",
        "repurchase": "Evaluate SaaS candidates; plan data migration. Loop in procurement.",
        "replatform": "Hand off to aws-containers and/or aws-database-migration. Use aws-cdk for IaC.",
        "refactor": "Hand off to aws-serverless / aws-amplify / aws-transform depending on target.",
    }
    return hints.get(r, "")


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
