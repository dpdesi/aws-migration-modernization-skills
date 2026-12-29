"""Evidence-led in-place improvement and technical-debt opportunities."""
from __future__ import annotations
from collections import defaultdict
from cloud_assessment.domain import (AssessmentError, as_list, evidence_map, evidence_issues,
    iso_date, nonempty, number, validate_workload, workload_list)
from cloud_assessment.decision import validate_policy

ACTION_TYPES={"right-size","replatform","repurchase","refactor","retire","lifecycle-upgrade"}
LIFECYCLE_SEVERITY={"retired":"critical","unsupported":"critical","deprecated":"high","extended_support":"high","approaching_eol":"medium","supported":"none"}

def assess_modernization(payload:dict, policy:dict)->dict:
    validate_policy(policy)
    results=[]
    for w in workload_list(payload):
        v=validate_workload(w,policy);em=evidence_map(w)
        if v["errors"]:
            results.append({"workload_id":w.get("workload_id"),"status":"invalid_input","validation":v,"opportunities":[]});continue
        findings=w.get("optimization_findings",[])
        if not isinstance(findings,list):raise AssessmentError("optimization_findings must be an array")
        opportunities=[];unknown=[];seen=set()
        for f in findings:
            if not isinstance(f,dict) or not nonempty(f.get("id")) or f.get("action") not in ACTION_TYPES:
                raise AssessmentError("Finding requires unique id and supported action")
            if f["id"] in seen:raise AssessmentError("Duplicate finding id")
            seen.add(f["id"])
            issues=evidence_issues(f.get("evidence_refs"),em,as_of=iso_date(policy["assessment_date"]),max_age_days=policy.get("evidence_max_age_days"))
            if not nonempty(f.get("rationale")):issues.append("rationale missing")
            if f.get("action")=="retire" and not (f.get("owner_support") is True and f.get("dependency_review") is True and f.get("retention_review") is True):
                issues.append("retire requires documented owner, dependency and retention review")
            if f.get("action")=="right-size" and f.get("performance_impact_review")!="pass":
                issues.append("right-size requires performance-impact review")
            if f.get("action") in {"replatform","repurchase","refactor","lifecycle-upgrade"} and f.get("compatibility_review")!="pass":
                issues.append("change requires compatibility review")
            if v["mandatory_gaps"]:issues.append("workload inventory has mandatory gaps")
            if payload.get("import_issues"):issues.append("unresolved inventory import issues")
            record={"id":f["id"],"action":f["action"],"component_id":f.get("component_id"),
                    "evidence_refs":as_list(f.get("evidence_refs")),"rationale":f.get("rationale"),
                    "status":"requires_evidence" if issues else "proposed_for_review","blockers":issues}
            # A provided saving is a source estimate, not independently confirmed realised savings.
            saving=f.get("estimated_monthly_savings")
            if isinstance(saving,dict) and number(saving.get("amount")) and nonempty(saving.get("currency")) and not issues:
                record["source_estimated_monthly_savings"]=saving
            opportunities.append(record)
        debt=[]
        for c in w.get("components",[]):
            life=c.get("lifecycle")
            if life is None:
                unknown.append(c["id"]+": lifecycle unverified");continue
            if not isinstance(life,dict):raise AssessmentError("lifecycle must be an object")
            status=life.get("status")
            issues=evidence_issues(life.get("evidence_refs"),em,as_of=iso_date(policy["assessment_date"]),max_age_days=policy.get("evidence_max_age_days"))
            if status not in LIFECYCLE_SEVERITY:issues.append("unknown lifecycle status")
            if not nonempty(life.get("source_reference")):issues.append("official lifecycle reference missing")
            if issues:
                unknown.append(c["id"]+": "+"; ".join(issues));continue
            sev=LIFECYCLE_SEVERITY[status]
            debt.append({"component_id":c["id"],"status":status,"severity":sev,
                         "source_reference":life["source_reference"],"evidence_refs":life["evidence_refs"]})
        opportunities.sort(key=lambda o:(o["status"]!="proposed_for_review",o["action"],o["id"]))
        results.append({"workload_id":w.get("workload_id"),"status":"proposed_for_review" if any(o["status"]=="proposed_for_review" for o in opportunities) else "needs_evidence" if (unknown or v["mandatory_gaps"] or opportunities) else "no_evidenced_change",
                        "validation":v,"opportunities":opportunities,"technical_debt":debt,"unknowns":unknown+list(payload.get("import_issues",[])),
                        "note":"No automatic right-size or retire; compare costs/risks and approve the selected change separately."})
    return {"schema_version":"2.0","policy_version":policy["policy_version"],"results":results}
