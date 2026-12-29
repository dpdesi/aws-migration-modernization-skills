"""Offline source adapters; raw evidence stays outside the public repository."""
from __future__ import annotations
import csv
from collections import OrderedDict
from copy import deepcopy
from typing import Any
from cloud_assessment.domain import AssessmentError, PLATFORMS, DEPLOYMENT_MODELS, SCHEMA_VERSION, nonempty

# This mapping changes representation only, not the workload-placement decision.
LEGACY_DEPLOYMENT = {"ec2":"vm", "ec2-with-ecs":"container", "ec2-with-eks":"container",
                     "fargate":"container", "lambda":"serverless", "app-runner":"container"}

def _legacy_workload(row: dict, source: str, index: int) -> tuple[dict, list[str]]:
    issues = []
    wid = row.get("workload_id") or row.get("id")
    if not nonempty(wid):
        wid = f"UNRESOLVED-{index}"
        issues.append(f"{wid}: source supplied no stable workload ID; reconcile before assessment")
    original = row.get("deployment_model", row.get("deployment_target"))
    model = LEGACY_DEPLOYMENT.get(original, original)
    if model not in DEPLOYMENT_MODELS:
        model = None
    eid = f"{wid}-import"
    timestamp = row.get("observed_at")
    evidence = [{"id":eid,"source":row.get("source_system") or f"{source}_supplied_export",
                 "observed_at":timestamp,"quality":"provided" if timestamp else "unverified"}]
    components = []
    if model is not None or row.get("language") or row.get("runtime_version"):
        components.append({"id":f"{wid}-application","kind":"application",
                           "source_platform":source,"source_estate_id":row.get("source_estate_id"),
                           "deployment_model":model,"runtime":row.get("runtime_version") or row.get("language"),
                           "evidence_refs":[eid]})
    db = row.get("datastore_type")
    if db and db != "none":
        components.append({"id":f"{wid}-database","kind":"database","engine":db,
                           "hosting":"self_managed" if row.get("datastore_self_managed") is True else
                                     ("managed" if row.get("datastore_self_managed") is False else None),
                           "source_platform":source,"source_estate_id":row.get("source_estate_id"),
                           "deployment_model":"managed" if row.get("datastore_self_managed") is False else None,
                           "evidence_refs":[eid]})
    cost = row.get("current_cost")
    for key in ("annual_onprem_cost_usd","annual_aws_cost_usd"):
        if key in row and row[key] is not None and cost is None:
            cost = {"amount":row[key],"currency":"USD","period":"annual","basis":"legacy_supplied","evidence_refs":[eid]}
    if not timestamp:
        issues.append(f"{wid}: source observation date unknown")
    result = {"schema_version":SCHEMA_VERSION,"workload_id":wid,"name":row.get("name"),
              "source_platform":source,"source_estate_id":row.get("source_estate_id") or row.get("account_id") or row.get("site_id") or row.get("project_id"),
              "environment":row.get("environment"),"owner_id":row.get("owner_id") or row.get("owner_team"),
              "criticality":row.get("criticality") or row.get("business_criticality"),
              "components":components,"requirements":[],"dependencies":[],"dependencies_confirmed":False,
              "evidence":evidence,"current_cost":cost,"utilisation_profile":None,
              "target_platforms_to_assess":row.get("target_platforms_to_assess",[]),
              "legacy_observations":{k:row[k] for k in ("active_users_90d","change_frequency","regulatory_constraints",
                 "license_lock_in","time_pressure_months","managed_service_match","dependency_count_inbound","dependency_count_outbound",
                 "cloud_native_benefit","vmware_native","compute_optimizer_finding") if k in row}}
    if wid.startswith("UNRESOLVED-"):
        result["identity_unresolved"]=True
    return result, issues


def normalize_json(payload: Any, source: str) -> dict:
    if source not in PLATFORMS:
        raise AssessmentError("Unknown source platform")
    if isinstance(payload, dict) and "workloads" in payload:
        rows = payload["workloads"]
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = [payload]
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows) or not rows:
        raise AssessmentError("Expected an object or non-empty workload array")
    workloads, issues = [], []
    for i,row in enumerate(rows,1):
        if row.get("schema_version") == SCHEMA_VERSION:
            if row.get("source_platform") != source:
                raise AssessmentError("Source selector conflicts with canonical source_platform")
            workloads.append(deepcopy(row))
        else:
            w, w_issues = _legacy_workload(row,source,i)
            workloads.append(w);issues.extend(w_issues)
    return {"schema_version":SCHEMA_VERSION,"workloads":workloads,"import_issues":issues}


def normalize_csv(file, source: str, mapping: dict[str,str] | None = None) -> dict:
    """Map curated CSV columns to canonical names. Multiple rows per workload are supported."""
    if source not in PLATFORMS:
        raise AssessmentError("Unknown source platform")
    rows=csv.DictReader(file)
    mapping=mapping or {}
    groups: OrderedDict[str,dict] = OrderedDict()
    issues=[]
    for i,raw in enumerate(rows,1):
        if None in raw:
            raise AssessmentError(f"CSV row {i}: excess columns")
        row={k:(v.strip() if isinstance(v,str) and v.strip() else None) for k,v in raw.items()}
        for canonical, external in mapping.items():
            if external not in row:
                raise AssessmentError(f"Mapped CSV column missing: {external}")
            row[canonical]=row[external]
        wid=row.get("workload_id") or row.get("id")
        if not wid:
            wid=f"UNRESOLVED-{i}";issues.append(f"{wid}: workload identity missing")
        if wid not in groups:
            w, extra=_legacy_workload(row|{"workload_id":wid},source,i)
            w["components"]=[];w["evidence"]=[]
            if wid.startswith("UNRESOLVED-"):
                w["identity_unresolved"]=True
            groups[wid]=w
            issues.extend(extra)
        w=groups[wid]
        for key,field in (("name","name"),("owner_id","owner_id"),("environment","environment"),("criticality","criticality")):
            if nonempty(row.get(field)) and nonempty(w.get(key)) and row[field]!=w[key]:
                issues.append(f"{wid}: conflicting {key} ({i})")
                w[key]=None
        eid=f"{wid}-row-{i}"
        w["evidence"].append({"id":eid,"source":row.get("source_system") or f"{source}_curated_csv",
                              "observed_at":row.get("observed_at"),
                              "quality":"provided" if row.get("observed_at") else "unverified"})
        asset=row.get("asset_id") or f"UNRESOLVED-ASSET-{i}"
        if not row.get("asset_id"):
            issues.append(f"{wid}: row {i} missing asset_id")
        kind=row.get("component_kind") or "other"
        model=row.get("deployment_model") or row.get("deployment_target")
        w["components"].append({"id":asset,"kind":kind,"source_platform":source,
                                "source_estate_id":row.get("source_estate_id") or row.get("site_id"),
                                "deployment_model":model,"runtime":row.get("runtime"),"engine":row.get("engine"),
                                "evidence_refs":[eid]})
    if not groups:
        raise AssessmentError("CSV inventory is empty")
    return {"schema_version":SCHEMA_VERSION,"workloads":list(groups.values()),"import_issues":issues}
