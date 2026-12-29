"""Canonical inventory and evidence validation. No provider SDK dependencies."""
from __future__ import annotations

from datetime import datetime, date
from math import isfinite
from typing import Any

SCHEMA_VERSION = "2.0"
PLATFORMS = {"aws", "gcp", "onprem"}
CRITICALITIES = {"low", "medium", "high", "critical"}
COMPONENT_KINDS = {"application", "database", "compute", "storage", "network", "messaging", "saas", "mainframe", "other"}
DEPLOYMENT_MODELS = {"vm", "container", "bare-metal", "mainframe", "saas", "serverless", "managed", "other"}
GATE_STATES = {"pass", "fail", "unknown"}


class AssessmentError(ValueError):
    """Invalid assessment input, rather than a business decision."""


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def iso_date(value: Any) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def observed_date(value: Any) -> date | None:
    if not nonempty(value):
        return None
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return timestamp.date()
    except (ValueError, TypeError):
        return None


def number(value: Any, *, minimum: float = 0, maximum: float | None = None) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and isfinite(value) and value >= minimum
            and (maximum is None or value <= maximum))


def as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def workload_list(payload: Any) -> list[dict]:
    if not isinstance(payload, dict):
        raise AssessmentError("Inventory must be a JSON object")
    if "workloads" not in payload:
        return [payload]
    if not isinstance(payload["workloads"], list) or not payload["workloads"]:
        raise AssessmentError("workloads must be a non-empty array")
    if any(not isinstance(w, dict) for w in payload["workloads"]):
        raise AssessmentError("Each workload must be an object")
    return payload["workloads"]


def evidence_map(workload: dict) -> dict[str, dict]:
    return {e["id"]: e for e in as_list(workload.get("evidence"))
            if isinstance(e, dict) and nonempty(e.get("id"))}


def evidence_issues(refs: Any, evidence: dict[str, dict],
                    *, as_of: date | None = None, max_age_days: int | None = None) -> list[str]:
    if not isinstance(refs, list) or not refs:
        return ["missing evidence references"]
    reasons = []
    for ref in refs:
        if not nonempty(ref) or ref not in evidence:
            reasons.append(f"unresolved evidence reference: {ref!r}")
            continue
        item = evidence[ref]
        when = observed_date(item.get("observed_at"))
        if not nonempty(item.get("source")) or when is None:
            reasons.append(f"{ref}: missing source or observation timestamp")
        elif as_of is not None:
            days = (as_of - when).days
            if days < 0:
                reasons.append(f"{ref}: observation is after assessment date")
            elif max_age_days is not None and days > max_age_days:
                reasons.append(f"{ref}: observation is stale ({days} days)")
        if item.get("quality") in {"conflicting", "unknown", "unverified"}:
            reasons.append(f"{ref}: {item['quality']} evidence")
    return reasons


def _duplicates(values: list) -> set[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for v in values:
        if isinstance(v, str):
            if v in seen:
                duplicates.add(v)
            seen.add(v)
    return duplicates


def validate_workload(w: dict, policy: dict | None = None) -> dict:
    errors, gaps, warnings = [], [], []
    if w.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}")
    if w.get("identity_unresolved") is True:
        gaps.append("workload identity unresolved")
    for key in ("workload_id", "name"):
        if not nonempty(w.get(key)):
            errors.append(f"{key}: non-empty string required")
    if w.get("source_platform") not in PLATFORMS:
        errors.append("source_platform: expected aws, gcp or onprem")
    for key in ("source_estate_id", "owner_id", "environment", "criticality"):
        if not nonempty(w.get(key)):
            gaps.append(f"{key}: missing")
    if w.get("criticality") is not None and w["criticality"] not in CRITICALITIES:
        errors.append("criticality: invalid value")
    if "target_platforms_to_assess" in w:
        targets = w["target_platforms_to_assess"]
        if not isinstance(targets, list) or any(not isinstance(t, str) or t not in PLATFORMS for t in targets):
            errors.append("target_platforms_to_assess: invalid platform list")
    es = w.get("evidence")
    if not isinstance(es, list):
        errors.append("evidence: expected array")
    em = evidence_map(w)
    ids = []
    for e in as_list(es):
        if not isinstance(e, dict) or not nonempty(e.get("id")):
            errors.append("evidence entry: id required")
            continue
        ids.append(e["id"])
        if not nonempty(e.get("source")) or observed_date(e.get("observed_at")) is None:
            warnings.append(f"{e['id']}: missing provenance/timestamp")
    if _duplicates(ids):
        errors.append("duplicate evidence IDs: " + ", ".join(sorted(_duplicates(ids))))
    def check_refs(obj: dict, label: str, mandatory: bool = True) -> None:
        issues = evidence_issues(obj.get("evidence_refs"), em, as_of=iso_date((policy or {}).get("assessment_date")), max_age_days=(policy or {}).get("evidence_max_age_days"))
        for issue in issues:
            (gaps if mandatory else warnings).append(f"{label}: {issue}")

    comps = w.get("components")
    if not isinstance(comps, list):
        errors.append("components: expected array")
    elif not comps:
        gaps.append("components: no identified components")
    comp_ids = []
    for c in as_list(comps):
        if not isinstance(c, dict) or not nonempty(c.get("id")):
            errors.append("component: id required")
            continue
        comp_ids.append(c["id"])
        if c.get("kind") not in COMPONENT_KINDS:
            errors.append(f"{c['id']}: invalid component kind")
        if c.get("source_platform") is not None and c["source_platform"] not in PLATFORMS:
            errors.append(f"{c['id']}: invalid source platform")
        elif c.get("source_platform") not in {None, w.get("source_platform")} and not nonempty(c.get("source_estate_id")):
            gaps.append(f"{c['id']}: cross-platform component estate ID missing")
        if c.get("deployment_model") is not None and c["deployment_model"] not in DEPLOYMENT_MODELS:
            errors.append(f"{c['id']}: invalid deployment model")
        if c.get("deployment_model") is None and c.get("kind") in {"application", "compute"}:
            gaps.append(f"{c['id']}: deployment model unknown")
        check_refs(c, c["id"])
    if _duplicates(comp_ids):
        errors.append("duplicate component IDs: " + ", ".join(sorted(_duplicates(comp_ids))))
    for key in ("requirements", "dependencies"):
        if not isinstance(w.get(key), list):
            errors.append(f"{key}: expected array")
    requirements = as_list(w.get("requirements"))
    if not requirements:
        gaps.append("requirements: no confirmed requirements")
    req_ids = []
    for q in requirements:
        if not isinstance(q, dict) or not nonempty(q.get("id")):
            errors.append("requirement: id required")
            continue
        req_ids.append(q["id"])
        if not isinstance(q.get("mandatory"), bool):
            errors.append(f"{q['id']}: mandatory must be Boolean")
        if not nonempty(q.get("category")):
            errors.append(f"{q['id']}: category required")
        check_refs(q, q["id"], q.get("mandatory") is not False)
    if _duplicates(req_ids):
        errors.append("duplicate requirement IDs: " + ", ".join(sorted(_duplicates(req_ids))))
    if w.get("dependencies_confirmed") is not True:
        gaps.append("dependencies: coverage not confirmed")
    else:
        check_refs({"evidence_refs": w.get("dependency_evidence_refs")}, "dependency coverage")
    for d in as_list(w.get("dependencies")):
        if not isinstance(d, dict) or not nonempty(d.get("provider_workload_id")):
            errors.append("dependency: provider_workload_id required")
            continue
        if d.get("cutover_constraint") not in {"hard", "coexistent", "unknown"}:
            errors.append("dependency: invalid cutover_constraint")
        if d.get("cutover_constraint") == "unknown":
            gaps.append(f"dependency {d['provider_workload_id']}: cutover constraint unknown")
        check_refs(d, f"dependency {d['provider_workload_id']}")
    # Keep measured cost and utilisation distinct from candidate estimates.
    for key in ("current_cost", "utilisation_profile"):
        value = w.get(key)
        if value is None:
            warnings.append(f"{key}: unknown")
        elif not isinstance(value, dict):
            errors.append(f"{key}: expected object or null")
        else:
            check_refs(value, key, mandatory=False)
    if not isinstance(w.get("candidate_evaluations", {}), dict):
        errors.append("candidate_evaluations: expected object")
    if not isinstance(w.get("foundation_requirements", []), list) or any(
        not nonempty(v) for v in as_list(w.get("foundation_requirements"))
    ):
        errors.append("foundation_requirements: expected non-empty identifiers")
    if "exit_deadline" in w and w["exit_deadline"] is not None and iso_date(w["exit_deadline"]) is None:
        errors.append("exit_deadline: expected ISO date")
    # Completeness measures coverage, not probability. Mandatory gaps remain separate.
    checks = [
        nonempty(w.get("workload_id")), nonempty(w.get("name")),
        w.get("source_platform") in PLATFORMS, nonempty(w.get("source_estate_id")),
        nonempty(w.get("owner_id")), nonempty(w.get("environment")),
        w.get("criticality") in CRITICALITIES, bool(comps), bool(requirements),
        w.get("dependencies_confirmed") is True, bool(em),
        isinstance(w.get("current_cost"), dict), isinstance(w.get("utilisation_profile"), dict),
    ]
    score = round(100 * sum(checks) / len(checks))
    return {"workload_id": w.get("workload_id"), "completeness_score": score,
            "errors": sorted(set(errors)), "mandatory_gaps": sorted(set(gaps)),
            "warnings": sorted(set(warnings)), "ready_for_assessment": not errors and not gaps}


def validate_inventory(payload: dict, policy: dict | None = None) -> dict:
    results = [validate_workload(w, policy) for w in workload_list(payload)]
    duplicates = _duplicates([w["workload_id"] for w in results])
    errors = ["duplicate workload IDs: " + ", ".join(sorted(duplicates))] if duplicates else []
    return {"schema_version": SCHEMA_VERSION, "workloads": results,
            "errors": errors,
            "valid": not errors and all(not w["errors"] for w in results),
            "ready": not errors and all(w["ready_for_assessment"] for w in results)}
