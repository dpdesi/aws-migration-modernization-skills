"""Normalise curated optimisation observations without aggregating overlapping savings."""
from copy import deepcopy
from cloud_assessment.domain import AssessmentError, nonempty, number, observed_date, PLATFORMS, workload_list

ACTIONS={"right-size","replatform","repurchase","refactor","retire","lifecycle-upgrade"}
FINDING_ACTIONS={"over-provisioned":"right-size","under-provisioned":"right-size",
                 "oversized":"right-size","undersized":"right-size"}

def import_signals(inventory, payload, source):
    if source not in PLATFORMS:raise AssessmentError("Unknown signal source")
    out=deepcopy(inventory)
    rows=payload.get("recommendations",payload.get("findings")) if isinstance(payload,dict) else None
    if not isinstance(rows,list):raise AssessmentError("recommendations or findings must be an array")
    ws=workload_list(out);byid={w["workload_id"]:w for w in ws};issues=[];seen=set()
    if len(byid)!=len(ws):raise AssessmentError("Duplicate workload IDs in inventory")
    for i,row in enumerate(rows,1):
        if not isinstance(row,dict):raise AssessmentError("Signal record must be an object")
        wid=row.get("workload_id")
        if wid not in byid:issues.append(f"Signal row {i}: non-resolved workload ID");continue
        w=byid[wid]
        action=row.get("action") or FINDING_ACTIONS.get(row.get("finding"))
        rid=row.get("resource_id")
        fid=row.get("finding_id") or (f"{source}:{rid}:{action}" if nonempty(rid) else None)
        if not nonempty(fid) or not nonempty(rid) or action not in ACTIONS:
            issues.append(f"{wid}: signal row {i} missing resource ID, finding ID or supported action");continue
        key=(wid,source,rid,action)
        if key in seen:issues.append(f"{wid}: overlapping signal for {rid}/{action}, reconcile instead of summing");continue
        seen.add(key)
        if not nonempty(row.get("source_reference")) or observed_date(row.get("observed_at")) is None:
            issues.append(f"{wid}: signal {fid} missing evidence origin or observation date");continue
        eid=f"signal:{fid}"
        if any(e.get("id")==eid for e in w.get("evidence",[])):
            issues.append(f"{wid}: duplicate signal evidence {eid}");continue
        if any(f.get("id")==fid for f in w.get("optimization_findings",[])):
            issues.append(f"{wid}: duplicate finding {fid}");continue
        w.setdefault("evidence",[]).append({"id":eid,"source":row["source_reference"],"observed_at":row["observed_at"],"quality":"provided"})
        rationale=row.get("rationale") or row.get("finding")
        record={"id":fid,"action":action,"component_id":row.get("component_id"),
                "resource_id":rid,"source_platform":source,"rationale":rationale,"evidence_refs":[eid],
                "performance_impact_review":row.get("performance_impact_review"),
                "compatibility_review":row.get("compatibility_review")}
        # Underprovisioned is not a saving signal. Never combine source alternatives.
        saving=row.get("estimated_monthly_savings")
        if saving is None and source=="aws" and "estimated_monthly_savings_usd" in row:
            saving={"amount":row["estimated_monthly_savings_usd"],"currency":"USD"}
        if row.get("finding") not in {"under-provisioned","undersized"} and isinstance(saving,dict) and number(saving.get("amount")) and nonempty(saving.get("currency")):
            record["estimated_monthly_savings"]=saving
        w.setdefault("optimization_findings",[]).append(record)
    if "workloads" not in out:out={"schema_version":"2.0","workloads":ws}
    out["import_issues"]=out.get("import_issues",[])+issues
    return out
