#!/usr/bin/env python3
"""
Score technical debt for an AWS workload's components.

Reads a list of components (Lambda runtimes, RDS engine versions, deprecated
service usage, etc.) and emits a per-component urgency score (0-10) plus an
aggregate workload-level tech-debt score. Used as input to
modernization_recommender.py.

INPUT SCHEMA:
{
  "workload_name": "Customer Portal",
  "components": [
    {"type": "lambda_runtime", "name": "checkout-fn", "value": "nodejs16.x"},
    {"type": "rds_engine", "name": "primary-db", "value": "postgres-13.4", "in_extended_support": false},
    {"type": "deprecated_service", "name": "old-pipeline", "value": "codestar"},
    {"type": "compute_arch", "name": "web-tier", "value": "x86_64", "graviton_eligible": true},
    {"type": "container_image_age_days", "name": "api-image", "value": 540, "has_critical_cves": false},
    {"type": "anti_pattern", "name": "single-az-rds", "value": "single_az_production_db"}
  ]
}

USAGE:
  python tech_debt_scorer.py --input components.json --pretty

NOTE: EOL dates and deprecated-service lists shift over time. The scoring tables in
this script are a starting point — verify against current AWS docs for production
decisions. See references/tech_debt_signals.md for explanation.
"""

import argparse
import json
import sys
from typing import Any, Dict, List


# Approximate Lambda runtime status as of late 2025. Verify against current AWS docs.
LAMBDA_RUNTIME_STATUS: Dict[str, str] = {
    "nodejs10.x": "blocked",
    "nodejs12.x": "blocked",
    "nodejs14.x": "blocked",
    "nodejs16.x": "deprecated",
    "nodejs18.x": "approaching_deprecation",
    "nodejs20.x": "supported",
    "nodejs22.x": "supported",
    "python3.6": "blocked",
    "python3.7": "blocked",
    "python3.8": "deprecated",
    "python3.9": "approaching_deprecation",
    "python3.10": "supported",
    "python3.11": "supported",
    "python3.12": "supported",
    "python3.13": "supported",
    "java8": "blocked",
    "java8.al2": "approaching_deprecation",
    "java11": "supported",
    "java17": "supported",
    "java21": "supported",
    "dotnet6": "approaching_deprecation",
    "dotnet8": "supported",
    "go1.x": "deprecated",
    "ruby2.7": "blocked",
    "ruby3.2": "supported",
    "ruby3.3": "supported",
    "provided": "deprecated",
    "provided.al2": "supported",
    "provided.al2023": "supported",
}

RUNTIME_STATUS_SCORE = {
    "blocked": 10,
    "deprecated": 7,
    "approaching_deprecation": 5,
    "supported": 0,
}

# Approximate deprecated AWS services. Verify before relying on this list.
DEPRECATED_SERVICES = {
    "cloud9": ("retired", 9),
    "codestar": ("retired", 9),
    "codecommit": ("restricted", 5),  # restricted to existing customers
    "ml": ("long-retired", 10),
    "elasticache-memcached-pre-1.6": ("deprecated", 6),
    "classic-load-balancer": ("deprecated", 4),
    "ec2-classic": ("retired", 10),
    "app-runner": ("sunsetting", 7),
    "simple-workflow": ("legacy", 4),
}

# Architectural anti-patterns
ANTI_PATTERN_SCORES: Dict[str, int] = {
    "single_az_production_db": 7,
    "ec2_with_manual_orchestration": 5,
    "self_hosted_ci_on_ec2": 4,
    "self_hosted_logs_on_ec2": 4,
    "iam_users_for_cross_account": 6,
    "hardcoded_credentials": 9,
    "http_only_listener": 9,
    "public_s3_bucket_unintended": 9,
    "no_cloudtrail": 7,
    "single_region_cloudtrail": 4,
}


def score_component(c: Dict[str, Any]) -> Dict[str, Any]:
    ctype = c.get("type")
    name = c.get("name", "(unnamed)")
    value = c.get("value")
    score = 0
    rationale = ""

    if ctype == "lambda_runtime":
        status = LAMBDA_RUNTIME_STATUS.get(str(value), "unknown")
        score = RUNTIME_STATUS_SCORE.get(status, 3)
        rationale = f"Lambda runtime {value!r} status: {status}"
        if status == "unknown":
            rationale += " (not in lookup; verify against AWS docs)"

    elif ctype == "rds_engine":
        if c.get("in_extended_support"):
            score = 8
            rationale = f"RDS engine {value} in extended support — paying premium"
        else:
            # heuristic: parse version, infer minor-version-behind
            score = 4
            rationale = f"RDS engine {value} — verify version against current standard support"

    elif ctype == "deprecated_service":
        info = DEPRECATED_SERVICES.get(str(value).lower())
        if info:
            status, base = info
            score = base
            rationale = f"Service {value} status: {status}"
        else:
            score = 3
            rationale = f"Service {value} — not in deprecated list; check current AWS announcements"

    elif ctype == "compute_arch":
        if value == "x86_64" and c.get("graviton_eligible"):
            score = 3
            rationale = "x86_64 but Graviton-eligible — easy ~20% compute savings"
        elif value in {"arm64", "aarch64"}:
            score = 0
            rationale = "Already on Graviton"
        else:
            score = 0
            rationale = "Architecture acceptable"

    elif ctype == "container_image_age_days":
        days = int(value or 0)
        critical = c.get("has_critical_cves")
        if critical:
            score = 9
            rationale = f"Container image {days} days old + critical CVEs — patch urgently"
        elif days > 365:
            score = 5
            rationale = f"Container image {days} days old — refresh"
        elif days > 180:
            score = 3
            rationale = f"Container image {days} days old — schedule refresh"
        else:
            score = 0
            rationale = "Container image age acceptable"

    elif ctype == "anti_pattern":
        score = ANTI_PATTERN_SCORES.get(str(value), 3)
        rationale = f"Architectural anti-pattern: {value}"

    else:
        score = 0
        rationale = f"Unknown component type {ctype!r} — no score applied"

    if score >= 8:
        urgency = "critical"
    elif score >= 5:
        urgency = "high"
    elif score >= 3:
        urgency = "medium"
    else:
        urgency = "low"

    return {
        "component": name,
        "type": ctype,
        "value": value,
        "score": score,
        "urgency": urgency,
        "rationale": rationale,
    }


def aggregate(component_scores: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not component_scores:
        return {"aggregate_score": 0, "aggregate_urgency": "low", "critical_count": 0, "high_count": 0}
    scores = [c["score"] for c in component_scores]
    # Aggregate is the max (worst component drives urgency) blended with the count of high+ items
    max_score = max(scores)
    high_count = sum(1 for s in scores if s >= 5)
    critical_count = sum(1 for s in scores if s >= 8)
    aggregate_score = min(10, max_score + min(2, high_count - 1) if high_count > 1 else max_score)
    if critical_count > 0:
        urgency = "critical"
    elif aggregate_score >= 5:
        urgency = "high"
    elif aggregate_score >= 3:
        urgency = "medium"
    else:
        urgency = "low"
    return {
        "aggregate_score": round(aggregate_score, 1),
        "aggregate_urgency": urgency,
        "critical_count": critical_count,
        "high_count": high_count,
        "total_components_scored": len(component_scores),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="Path to components JSON (or omit for stdin)")
    ap.add_argument("--pretty", action="store_true", help="Pretty-print output")
    args = ap.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            payload = json.load(f)
    else:
        payload = json.load(sys.stdin)

    components = payload.get("components", [])
    scored = [score_component(c) for c in components]
    agg = aggregate(scored)

    output = {
        "workload": payload.get("workload_name", "(unnamed)"),
        "summary": agg,
        "components": sorted(scored, key=lambda c: -c["score"]),
        "next_step_hint": (
            "Feed aggregate_score into modernization_recommender.py as `tech_debt_score`. "
            "Critical items should drive Replatform/Refactor priority."
        ),
    }
    print(json.dumps(output, indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
