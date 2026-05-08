#!/usr/bin/env python3
"""
Validate a workload inventory and score discovery completeness per workload.

Reads JSON from --input or stdin (single workload OR a portfolio with a
"workloads" array) and writes a validation report to stdout.

For each workload:
  - Schema validation (types, enum values, required fields present)
  - Completeness score 0-100 based on which fields are populated
  - Confidence band: high (>=75) / medium (50-74) / low (<50)
  - List of missing or invalid fields with suggestions for how to fill them

Use this BEFORE running seven_rs_recommender.py — workloads with low completeness
will get low-confidence R recommendations, wasting stakeholder time.

USAGE:
  python inventory_validator.py --input inventory.json --pretty
  python inventory_validator.py --input inventory.json --min-score 60   # exit non-zero if any workload below threshold
"""

import argparse
import json
import sys
from typing import Any, Dict, List, Tuple


# Field weights for completeness scoring. Total intentionally exceeds 100;
# scores are capped at 100. Weights reflect how much each field affects the
# recommender's confidence.
FIELD_WEIGHTS: Dict[str, int] = {
    # Identity / required
    "name": 10,
    "deployment_target": 10,
    # Business signal — drives Retire/Retain
    "business_criticality": 12,
    "active_users_90d": 10,
    "change_frequency": 10,
    # Technical signal — drives Replatform/Refactor/Repurchase
    "datastore_type": 8,
    "datastore_self_managed": 6,
    "language": 5,
    "managed_service_match": 8,
    # Constraints
    "regulatory_constraints": 5,
    "license_lock_in": 4,
    "saas_replacement_available": 5,
    # Sizing & cost
    "annual_onprem_cost_usd": 7,
    # Migration context
    "time_pressure_months": 5,
    "vmware_native": 3,
    # Cloud-native fit
    "cloud_native_benefit": 6,
    # Dependencies
    "dependency_count_inbound": 3,
    "dependency_count_outbound": 3,
}

REQUIRED_FIELDS = {"name", "deployment_target"}

ENUM_FIELDS: Dict[str, set] = {
    "business_criticality": {"low", "medium", "high", "critical"},
    "change_frequency": {"none", "low", "medium", "high"},
    "deployment_target": {"vm", "container", "bare-metal", "mainframe", "saas", "serverless"},
    "datastore_type": {"mysql", "postgresql", "oracle", "sqlserver", "mongodb", "redis", "dynamodb", "none", "other"},
    "cloud_native_benefit": {"low", "medium", "high"},
}

NUMERIC_FIELDS = {
    "active_users_90d",
    "annual_onprem_cost_usd",
    "time_pressure_months",
    "dependency_count_inbound",
    "dependency_count_outbound",
}

BOOLEAN_FIELDS = {
    "datastore_self_managed",
    "license_lock_in",
    "saas_replacement_available",
    "vmware_native",
}

LIST_FIELDS = {"regulatory_constraints"}


# Suggestions for how to source each field — printed alongside missing fields
FIELD_SOURCE_HINTS: Dict[str, str] = {
    "business_criticality": "Business owner interview (see assets/discovery_interview.md)",
    "active_users_90d": "Application logs, APM (Datadog/New Relic), or load balancer metrics",
    "change_frequency": "Source control history (commits in last 90/180/365 days)",
    "regulatory_constraints": "Compliance team / data classification register",
    "license_lock_in": "Procurement / contract review",
    "saas_replacement_available": "Architecture review",
    "managed_service_match": "Architecture review (e.g., self-hosted Postgres → rds-postgres)",
    "annual_onprem_cost_usd": "Finance / fully-loaded TCO calculation (see references/tco_modeling.md)",
    "time_pressure_months": "Program plan / data center exit deadline",
    "vmware_native": "vCenter / hypervisor inventory",
    "cloud_native_benefit": "Architecture review — does scale-to-zero / global / ML matter?",
    "dependency_count_inbound": "ADS network connections, APM service map",
    "dependency_count_outbound": "ADS network connections, APM service map",
    "datastore_type": "Architecture review",
    "datastore_self_managed": "Architecture review",
    "language": "Architecture review / source control",
    "deployment_target": "Inventory tool (ADS, vCenter, CMDB)",
}


def validate_workload(w: Dict[str, Any]) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    populated: List[str] = []
    missing: List[Dict[str, str]] = []

    # Required field check
    for f in REQUIRED_FIELDS:
        if f not in w or w[f] in (None, "", []):
            errors.append(f"missing required field: {f}")

    # Score by populated fields
    score = 0
    for field, weight in FIELD_WEIGHTS.items():
        val = w.get(field)
        if val is None or val == "" or val == []:
            missing.append({"field": field, "weight": weight, "how_to_fill": FIELD_SOURCE_HINTS.get(field, "")})
            continue

        # Type check
        if field in ENUM_FIELDS:
            if val not in ENUM_FIELDS[field]:
                errors.append(f"{field}={val!r} not in allowed values {sorted(ENUM_FIELDS[field])}")
                continue
        elif field in NUMERIC_FIELDS and not isinstance(val, (int, float)):
            errors.append(f"{field} must be numeric, got {type(val).__name__}")
            continue
        elif field in BOOLEAN_FIELDS and not isinstance(val, bool):
            errors.append(f"{field} must be boolean, got {type(val).__name__}")
            continue
        elif field in LIST_FIELDS and not isinstance(val, list):
            errors.append(f"{field} must be a list, got {type(val).__name__}")
            continue

        score += weight
        populated.append(field)

    score = min(score, 100)

    if score >= 75:
        confidence = "high"
    elif score >= 50:
        confidence = "medium"
    else:
        confidence = "low"
        warnings.append("completeness <50 — recommender output will be low-confidence; gather more discovery data first")

    # Sanity warnings
    if w.get("active_users_90d") == 0 and w.get("business_criticality") == "critical":
        warnings.append("active_users_90d=0 but business_criticality=critical — confirm with business owner (likely retire candidate, or data is wrong)")
    if w.get("datastore_self_managed") and not w.get("managed_service_match"):
        warnings.append("self-managed datastore with no managed_service_match identified — consider whether RDS/ElastiCache/etc. fits")

    return {
        "workload": w.get("name", "(unnamed)"),
        "completeness_score": score,
        "confidence": confidence,
        "errors": errors,
        "warnings": warnings,
        "populated_fields": populated,
        "missing_fields": sorted(missing, key=lambda m: -m["weight"]),
        "ready_for_recommender": score >= 50 and not errors,
    }


def validate_inventory(payload: Dict[str, Any]) -> Dict[str, Any]:
    if "workloads" in payload and isinstance(payload["workloads"], list):
        results = [validate_workload(w) for w in payload["workloads"]]
    else:
        # Single-workload mode
        results = [validate_workload(payload)]

    total = len(results)
    ready = sum(1 for r in results if r["ready_for_recommender"])
    by_confidence = {"high": 0, "medium": 0, "low": 0}
    for r in results:
        by_confidence[r["confidence"]] += 1

    avg_score = round(sum(r["completeness_score"] for r in results) / total, 1) if total else 0

    return {
        "summary": {
            "total_workloads": total,
            "ready_for_recommender": ready,
            "by_confidence": by_confidence,
            "average_completeness_score": avg_score,
        },
        "workloads": results,
        "next_steps": _next_steps(results),
    }


def _next_steps(results: List[Dict[str, Any]]) -> List[str]:
    steps = []
    low_count = sum(1 for r in results if r["confidence"] == "low")
    if low_count:
        steps.append(f"{low_count} workload(s) have low completeness — fill gaps via stakeholder interviews before running recommender")
    error_count = sum(1 for r in results if r["errors"])
    if error_count:
        steps.append(f"{error_count} workload(s) have schema errors — fix before proceeding")
    if all(r["ready_for_recommender"] for r in results):
        steps.append("All workloads ready — proceed to scripts/seven_rs_recommender.py")
    return steps


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="Path to inventory JSON (single workload OR {workloads:[...]}). Omit for stdin.")
    ap.add_argument("--pretty", action="store_true", help="Pretty-print output")
    ap.add_argument("--min-score", type=int, default=0, help="Exit non-zero if any workload below this completeness score")
    args = ap.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            payload = json.load(f)
    else:
        payload = json.load(sys.stdin)

    report = validate_inventory(payload)
    print(json.dumps(report, indent=2 if args.pretty else None))

    if args.min_score:
        below = [r for r in report["workloads"] if r["completeness_score"] < args.min_score]
        if below:
            return 2
    if any(r["errors"] for r in report["workloads"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
