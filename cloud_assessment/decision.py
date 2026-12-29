"""Policy-gated deterministic candidate evaluation and review evidence."""
from __future__ import annotations
from copy import deepcopy
import hashlib
import json
from typing import Any
from cloud_assessment.domain import (AssessmentError, SCHEMA_VERSION, PLATFORMS, GATE_STATES,
    as_list, evidence_map, evidence_issues, iso_date, nonempty, number, validate_workload, workload_list)

STRATEGIES = {"retire","retain","rehost","relocate","repurchase","replatform","refactor"}

def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def validate_policy(policy: dict) -> None:
    if not isinstance(policy,dict) or not nonempty(policy.get("policy_version")) or iso_date(policy.get("assessment_date")) is None:
        raise AssessmentError("Policy requires policy_version and explicit ISO assessment_date")
    weights=policy.get("weights")
    if not isinstance(weights,dict) or not weights or any(not nonempty(k) or not number(v) or v<=0 for k,v in weights.items()):
        raise AssessmentError("Policy weights must be positive finite numbers")
    if not isinstance(policy.get("common_target_gates"),list) or not all(nonempty(g) for g in policy["common_target_gates"]):
        raise AssessmentError("Policy common_target_gates must be a list of gate IDs")
    gates=policy.get("strategy_gates")
    if not isinstance(gates,dict) or any(s not in gates or not isinstance(gates[s],list) or any(not nonempty(g) for g in gates[s]) for s in STRATEGIES):
        raise AssessmentError("Policy must specify gates for all migration strategies")
    age=policy.get("evidence_max_age_days")
    if age is not None and (not isinstance(age,int) or isinstance(age,bool) or age<1):
        raise AssessmentError("evidence_max_age_days must be a positive integer")
    # Minimum safeguards cannot be removed by custom weights.
    common={"security","data_residency","licensing","resilience","compatibility","capacity","foundation","dependency_cutover","exit_deadline","cost_baseline","demand_profile"}
    required={"retire":{"business_owner_support","usage_and_dependencies","data_retention","exit_deadline"},
              "retain":{"retention_rationale","dependency_cutover","reassessment","exit_deadline"},
              "rehost":{"alternatives_compared"},"relocate":{"virtualisation_compatibility","alternatives_compared"},
              "repurchase":{"functional_fit","data_export_and_import"},"replatform":{"component_compatibility"},
              "refactor":{"engineering_capacity","business_value"}}
    if not common.issubset(policy["common_target_gates"]) or any(not r.issubset(gates[s]) for s,r in required.items()):
        raise AssessmentError("Policy cannot remove minimum safety gates")

def _applicable(pattern: str, workload: dict) -> str:
    comps=as_list(workload.get("components"))
    if not comps: return "unknown"
    if pattern=="vm":
        return "pass" if any(c.get("deployment_model")=="vm" for c in comps) else (
               "unknown" if any(c.get("deployment_model") is None for c in comps) else "fail")
    if pattern=="vmware":
        values=[c.get("hypervisor") for c in comps if c.get("deployment_model")=="vm"]
        if any(isinstance(v,str) and "vmware" in v.lower() for v in values): return "pass"
        if not values:
            return "unknown" if any(c.get("deployment_model") is None for c in comps) else "fail"
        return "unknown" if None in values else "fail"
    if pattern=="application":
        return "pass" if any(c.get("kind") in {"application","compute"} for c in comps) else "fail"
    if pattern=="database":
        return "pass" if any(c.get("kind")=="database" for c in comps) else "fail"
    return "pass"

def enumerate_candidates(workload: dict, target: str, catalogue: dict) -> list[dict]:
    if target not in {"aws","gcp"}:
        raise AssessmentError("V2 target catalogue currently supports aws and gcp; retain is available for on-premises")
    if not nonempty(catalogue.get("catalog_version")) or not isinstance(catalogue.get("patterns"),list):
        raise AssessmentError("Target catalogue requires version and patterns")
    if not any(isinstance(p,dict) and p.get("platform")==target for p in catalogue["patterns"]):
        raise AssessmentError(f"No target catalogue patterns for {target}")
    base=[
        {"id":"source-retain","platform":workload.get("source_platform"),"strategy":"retain","label":"Retain source","pattern":"Document rationale, dependencies and reassessment date","applicability":"any"},
        {"id":"retire","platform":None,"strategy":"retire","label":"Retire workload","pattern":"Owner-approved decommissioning and retention plan","applicability":"any"},
        {"id":"repurchase-saas","platform":"saas","strategy":"repurchase","label":"Replacement product / SaaS","pattern":"Verify functional fit, licensing and data migration","applicability":"any"},
    ]
    base.extend(deepcopy(p) for p in catalogue["patterns"] if p.get("platform")==target)
    ids=[p.get("id") for p in base]
    if len(set(ids))!=len(ids) or any(not nonempty(i) for i in ids) or any(p.get("strategy") not in STRATEGIES for p in base):
        raise AssessmentError("Invalid candidate catalogue IDs or strategies")
    return base

def _gate_value(gid: str, raw: Any, em: dict, policy: dict) -> dict:
    if not isinstance(raw,dict):
        return {"gate_id":gid,"status":"unknown","reason":"assessment evidence missing","evidence_refs":[]}
    status=raw.get("status")
    if status not in GATE_STATES:
        return {"gate_id":gid,"status":"unknown","reason":"invalid or missing gate status","evidence_refs":[]}
    refs=raw.get("evidence_refs")
    issues=evidence_issues(refs,em,as_of=iso_date(policy["assessment_date"]),max_age_days=policy.get("evidence_max_age_days"))
    if not nonempty(raw.get("rationale")):
        issues.append("rationale missing")
    if issues:
        return {"gate_id":gid,"status":"unknown","reason":"; ".join(issues),"evidence_refs":as_list(refs)}
    return {"gate_id":gid,"status":status,"reason":raw["rationale"],"evidence_refs":refs}

def _score(eval_: dict, em: dict, policy: dict) -> tuple[float | None, list[dict],list[str]]:
    metrics=eval_.get("metrics",{})
    if not isinstance(metrics,dict):
        metrics={}
    weights=policy["weights"]
    missing=[];parts=[]
    for name,weight in sorted(weights.items()):
        m=metrics.get(name)
        if not isinstance(m,dict) or not number(m.get("value"),maximum=5) or not nonempty(m.get("rationale")):
            missing.append(name);continue
        issues=evidence_issues(m.get("evidence_refs"),em,as_of=iso_date(policy["assessment_date"]),max_age_days=policy.get("evidence_max_age_days"))
        if issues:
            missing.append(name+" ("+"; ".join(issues)+")");continue
        parts.append({"metric":name,"value":m["value"],"weight":weight,"rationale":m["rationale"],"evidence_refs":m["evidence_refs"]})
    if missing:
        return None,parts,missing
    total=sum(p["value"]*p["weight"] for p in parts)/sum(weights.values())
    return round(total*20,4),parts,[]

def assess_workload(w: dict, target: str, policy: dict, catalogue: dict, prior: dict | None = None) -> dict:
    validate_policy(policy)
    targets=w.get("target_platforms_to_assess")
    if isinstance(targets,list) and targets and target not in targets:
        raise AssessmentError(f"{w.get('workload_id')}: target not within approved assessment scope")
    validation=validate_workload(w,policy)
    if w.get("identity_unresolved"):
        validation["mandatory_gaps"].append("workload identity unresolved")
        validation["ready_for_assessment"]=False
    em=evidence_map(w)
    candidates=[]
    base_hash=digest({"workload":w,"target":target,"policy":policy,"catalogue":catalogue})
    result={"schema_version":SCHEMA_VERSION,"workload_id":w.get("workload_id"),"name":w.get("name"),
            "source_platform":w.get("source_platform"),"owner_id":w.get("owner_id"),"criticality":w.get("criticality"),
            "exit_deadline":w.get("exit_deadline"),"foundation_requirements":w.get("foundation_requirements",[]),
            "dependencies":deepcopy(w.get("dependencies",[])),"dependency_coverage_confirmed":w.get("dependencies_confirmed") is True,
            "input_hash":base_hash,"policy_version":policy["policy_version"],"catalog_version":catalogue["catalog_version"],
            "status":"needs_evidence","recommended_candidate_id":None,"leading_eligible_candidate_id":None,
            "candidates":candidates,"validation":validation,"evidence_required":[],"approval":{"status":"not_requested"},
            "execution_handoff":None}
    if validation["errors"]:
        result["status"]="invalid_input";return result
    if validation["mandatory_gaps"]:
        result["evidence_required"]=validation["mandatory_gaps"]
        return result
    evals=w.get("candidate_evaluations",{})
    patterns=enumerate_candidates(w,target,catalogue)
    for item in patterns:
        cid=item["id"]; r=item["strategy"]
        c={"candidate_id":cid,"strategy":r,"target_platform":item["platform"],
           "label":item["label"],"pattern":item["pattern"],"reference":item.get("reference")}
        app=_applicable(item.get("applicability","any"),w)
        c["applicability"]=app
        supplied=evals.get(cid,{})
        if not isinstance(supplied,dict): supplied={}
        c["target_components"]=supplied.get("target_components",[])
        c["score"]=None;c["score_components"]=[];c["missing_metrics"]=[]
        c["gate_results"]=[]
        if app=="fail":
            c.update(eligibility="ineligible",reason="Pattern does not match observed component/deployment type")
            candidates.append(c);continue
        raw=supplied.get("gates",{})
        if not isinstance(raw,dict):raw={}
        required=list(policy["strategy_gates"][r])
        if r not in {"retire","retain"}:
            if not w.get("foundation_requirements"):
                c["eligibility"]="unknown";c["gate_results"]=[{"gate_id":"foundation_dependencies","status":"unknown","reason":"Specify prerequisite foundation capability IDs","evidence_refs":[]}]
                candidates.append(c);continue
            # All requirement checks are explicit, including documented non-applicability.
            required+=list(policy["common_target_gates"])
        required += ["requirement:"+q["id"] for q in w["requirements"] if q["mandatory"]]
        if app=="unknown":
            required += ["applicability"]
        gates=[_gate_value(g,raw.get(g),em,policy) for g in sorted(set(required))]
        if r not in {"retire", "retain"} and not any(g["status"]=="fail" for g in gates):
            # Target architecture must account for each observed source component.
            components=c["target_components"]
            mapped={}
            invalid=[]
            if not isinstance(components,list):
                invalid.append("target_components must be an array")
            else:
                for target_component in components:
                    if not isinstance(target_component,dict) or not nonempty(target_component.get("source_component_id")) or not nonempty(target_component.get("target")):
                        invalid.append("Each component mapping requires source_component_id and target")
                        continue
                    sid=target_component["source_component_id"]
                    if sid in mapped:
                        invalid.append("duplicate source component: "+sid)
                    mapped[sid]=target_component
                    invalid += evidence_issues(target_component.get("evidence_refs"),em,as_of=iso_date(policy["assessment_date"]),max_age_days=policy.get("evidence_max_age_days"))
            expected={comp["id"] for comp in w["components"]}
            if expected-set(mapped):invalid.append("unmapped source component(s): "+", ".join(sorted(expected-set(mapped))))
            if set(mapped)-expected:invalid.append("unknown source component(s): "+", ".join(sorted(set(mapped)-expected)))
            gates.append({"gate_id":"target_component_mapping","status":"unknown" if invalid else "pass",
                          "reason":"; ".join(invalid) if invalid else "Every source component has an evidenced target disposition",
                          "evidence_refs":sorted({r for m in mapped.values() for r in as_list(m.get("evidence_refs")) if isinstance(r,str)})})
        c["gate_results"]=gates
        states={g["status"] for g in gates}
        if "fail" in states:c["eligibility"]="ineligible"
        elif "unknown" in states:c["eligibility"]="unknown"
        else:
            c["eligibility"]="eligible"
            c["score"],c["score_components"],c["missing_metrics"]=_score(supplied,em,policy)
        candidates.append(c)
    eligible=sorted((c for c in candidates if c["eligibility"]=="eligible" and c["score"] is not None),
                    key=lambda c:(-c["score"],c["candidate_id"]))
    blocked=[c for c in candidates if c["eligibility"]=="unknown" or (c["eligibility"]=="eligible" and c["score"] is None)]
    result["leading_eligible_candidate_id"]=eligible[0]["candidate_id"] if eligible else None
    result["evidence_required"]=[f"{c['candidate_id']}: {g['gate_id']} ({g['reason']})" for c in blocked for g in c["gate_results"] if g["status"]=="unknown"]
    result["evidence_required"] += [f"{c['candidate_id']}: metric {m}" for c in blocked for m in c["missing_metrics"]]
    if blocked:
        result["status"]="needs_evidence"
    elif not eligible:
        result["status"]="no_eligible_candidate"
    elif len(eligible)>1 and eligible[0]["score"]==eligible[1]["score"]:
        result["status"]="needs_review";result["evidence_required"].append("Tied eligible candidates; select through documented human review")
    else:
        result["status"]="proposed";result["recommended_candidate_id"]=eligible[0]["candidate_id"]
    if prior and prior.get("approval",{}).get("status")=="approved":
        old=prior["approval"]
        # A matching hash is necessary, not sufficient: reapply the same review
        # validation to the current result, including tied candidates.
        if (result["status"] in {"proposed","needs_review"}
                and prior.get("workload_id")==result["workload_id"]
                and prior.get("input_hash")==base_hash and old.get("input_hash")==base_hash):
            try:
                return record_review(result,{**old,"workload_id":result["workload_id"]})
            except AssessmentError:
                pass
        result["approval"]={"status":"stale","prior_candidate_id":old.get("candidate_id")}
    return result

def assess_inventory(payload: dict, target: str, policy: dict, catalogue: dict, prior: dict | None=None) -> dict:
    rows=workload_list(payload)
    ids=[w.get("workload_id") for w in rows if nonempty(w.get("workload_id"))]
    if len(set(ids)) != len(ids):
        raise AssessmentError("Duplicate workload IDs")
    # Import conflicts are blockers; the input needs data reconciliation before decisions.
    prior_by_id={d.get("workload_id"):d for d in (prior or {}).get("decisions",[])}
    decisions=[assess_workload(w,target,policy,catalogue,prior_by_id.get(w.get("workload_id"))) for w in rows]
    if payload.get("import_issues"):
        for d in decisions:
            d["status"]="needs_evidence";d["approval"]={"status":"not_requested"}
            d["recommended_candidate_id"]=None
            d["execution_handoff"]=None
            d["evidence_required"].append("Inventory import issues must be reconciled: see import_issues")
    return {"schema_version":SCHEMA_VERSION,"policy_version":policy["policy_version"],"catalog_version":catalogue["catalog_version"],
            "target_platform":target,"import_issues":payload.get("import_issues",[]),"decisions":decisions}

def record_review(decision: dict, review: dict) -> dict:
    """Record review evidence supplied by a human; never perform execution."""
    if decision.get("status") not in {"proposed","needs_review"}:
        raise AssessmentError("Decision is not eligible for approval; resolve evidence first")
    if review.get("input_hash")!=decision.get("input_hash") or review.get("workload_id")!=decision.get("workload_id"):
        raise AssessmentError("Review does not match this version of the decision")
    for field in ("reviewer_id","evidence_ref","rationale","reviewed_at"):
        if not nonempty(review.get(field)):raise AssessmentError(f"Review requires {field}")
    if iso_date(review["reviewed_at"][:10]) is None:raise AssessmentError("reviewed_at must be an ISO date or timestamp")
    selected=next((c for c in decision["candidates"] if c["candidate_id"]==review.get("candidate_id") and c["eligibility"]=="eligible" and c["score"] is not None),None)
    if selected is None:raise AssessmentError("Selected candidate is not eligible and scored")
    result=deepcopy(decision)
    result["approval"]={"status":"approved","candidate_id":selected["candidate_id"],"input_hash":decision["input_hash"],
                        "reviewer_id":review["reviewer_id"],"reviewed_at":review["reviewed_at"],"evidence_ref":review["evidence_ref"],"rationale":review["rationale"]}
    result["status"]="approved";result["recommended_candidate_id"]=selected["candidate_id"]
    # Informational handoff only, not authority to execute.
    result["execution_handoff"]={"candidate_id":selected["candidate_id"],"target_platform":selected["target_platform"],
       "strategy":selected["strategy"],"pattern":selected["pattern"],"reference":selected.get("reference"),
       "status":"design_handoff_only","requires_separate_execution_authorisation":True,
       "target_components":selected.get("target_components",[])}
    return result
