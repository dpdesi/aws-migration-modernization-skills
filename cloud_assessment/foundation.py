"""Foundation capability mapping and human-reviewed readiness evidence."""
from cloud_assessment.domain import AssessmentError, nonempty, evidence_issues, iso_date
from cloud_assessment.decision import validate_policy

GCP_PATTERNS={
 "project-vending":("Project factory, Resource Manager folders/projects, IAM and Organisation Policy","https://docs.cloud.google.com/architecture/blueprints/security-foundations"),
 "resource-hierarchy":("Single organisation with environment folders as starting hypothesis; compare any justified separate administrative boundary","https://docs.cloud.google.com/architecture/landing-zones/decide-resource-hierarchy"),
 "workforce-identity":("Cloud Identity or Workforce Identity Federation; IAM and privileged access patterns","https://docs.cloud.google.com/iam/docs/workforce-identity-federation"),
 "network-segmentation":("Environment Shared VPCs; NCC only for required distinct VPC/hybrid connectivity","https://docs.cloud.google.com/architecture/blueprints/security-foundations/networking"),
 "traffic-inspection":("Evaluate Cloud NGFW, NVAs and explicit traffic-path validation","https://docs.cloud.google.com/architecture/landing-zones/decide-network-design"),
 "organisation-guardrails":("Organisation Policy resource constraints and IAM controls; do not equate with AWS SCPs","https://docs.cloud.google.com/architecture/blueprints/security-foundations"),
 "logging-audit":("Cloud Audit Logs and aggregated sinks; verify retention, access and test evidence","https://docs.cloud.google.com/logging/docs/export/aggregated_sinks")
}
def assess_foundation(payload:dict,policy:dict)->dict:
    validate_policy(policy)
    if payload.get("target_platform")!="gcp":
        raise AssessmentError("Initial foundation catalogue targets GCP")
    evidence=payload.get("evidence",[])
    if not isinstance(evidence,list) or any(not isinstance(e,dict) or not nonempty(e.get("id")) for e in evidence):
        raise AssessmentError("Foundation evidence requires IDs")
    em={e["id"]:e for e in evidence}
    if len(em)!=len(evidence):raise AssessmentError("Duplicate evidence IDs")
    records=payload.get("capabilities")
    if not isinstance(records,list) or not records:raise AssessmentError("capabilities: non-empty array required")
    results={};readiness={}
    for r in records:
        if not isinstance(r,dict) or not nonempty(r.get("id")) or not nonempty(r.get("capability")):
            raise AssessmentError("Capability requires id and capability key")
        cid=r["id"]
        if cid in results:raise AssessmentError("Duplicate capability ID")
        pattern=GCP_PATTERNS.get(r["capability"])
        gaps=[]
        if pattern is None:gaps.append("No verified GCP pattern in catalogue")
        if not nonempty(r.get("owner_id")):gaps.append("Capability owner missing")
        if not nonempty(r.get("requirement")):gaps.append("Cloud-independent requirement missing")
        if not nonempty(r.get("selected_pattern")):gaps.append("Reviewed target pattern missing")
        gaps+=evidence_issues(r.get("evidence_refs"),em,as_of=iso_date(policy["assessment_date"]),max_age_days=policy.get("evidence_max_age_days"))
        test=r.get("tests",[])
        if not isinstance(test,list) or not test:gaps.append("Acceptance tests missing");test=[]
        for t in test:
            if not isinstance(t,dict) or not nonempty(t.get("id")) or not nonempty(t.get("criterion")):
                gaps.append("Test ID and criterion missing");continue
            if t.get("status")!="pass":gaps.append(t["id"]+": test not passed")
            gaps+= [t["id"]+": "+i for i in evidence_issues(t.get("evidence_refs"),em,as_of=iso_date(policy["assessment_date"]),max_age_days=policy.get("evidence_max_age_days"))]
        approval=r.get("approval",{})
        if not isinstance(approval,dict) or approval.get("status")!="approved" or not nonempty(approval.get("reviewer_id")):
            gaps.append("Human readiness approval missing")
        elif evidence_issues(approval.get("evidence_refs"),em,as_of=iso_date(policy["assessment_date"]),max_age_days=policy.get("evidence_max_age_days")):
            gaps.append("Human approval evidence missing or invalid")
        status="ready" if not gaps else "needs_evidence"
        readiness[cid]=status
        results[cid]={"id":cid,"capability":r["capability"],"requirement":r.get("requirement"),
                      "candidate_pattern":pattern[0] if pattern else None,"reference":pattern[1] if pattern else None,
                      "selected_pattern":r.get("selected_pattern"),"readiness":status,"gaps":gaps}
    return {"schema_version":"2.0","target_platform":"gcp","capabilities":list(results.values()),
            "foundation_readiness":readiness,"note":"Readiness is based on supplied test and approval evidence; no infrastructure is changed."}
