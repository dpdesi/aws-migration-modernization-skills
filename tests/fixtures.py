"""Fictional evidence fixtures; no real organisation or resource identifiers."""
from copy import deepcopy
import json
from pathlib import Path
from cloud_assessment.decision import enumerate_candidates

ROOT=Path(__file__).resolve().parent.parent
POLICY=json.loads((ROOT/"policies/example.json").read_text())
CATALOGUE=json.loads((ROOT/"references/v2/target_catalog.json").read_text())

def workload(wid="example-01",source="aws",kind="application",model="vm"):
    e=f"{wid}-synthetic"
    c={"id":f"{wid}-component","kind":kind,"deployment_model":model,
       "source_platform":source,"source_estate_id":f"{source}-synthetic","evidence_refs":[e]}
    if source=="onprem":c["hypervisor"]="vmware";c["runtime"]="dotnet_framework"
    if kind=="database":c["engine"]="postgresql";c["hosting"]="managed"
    return {"schema_version":"2.0","workload_id":wid,"name":"Fictional workload "+wid,"source_platform":source,
            "source_estate_id":f"{source}-synthetic","environment":"nonprod","owner_id":"example-team","criticality":"low",
            "components":[c],"requirements":[{"id":"example-rto","category":"resilience","mandatory":True,"rto_minutes":60,"evidence_refs":[e]}],
            "dependencies":[],"dependencies_confirmed":True,"dependency_evidence_refs":[e],
            "evidence":[{"id":e,"source":"synthetic reviewed fixture","observed_at":"2026-12-20T00:00:00Z","quality":"provided"}],
            "current_cost":{"amount":100,"currency":"GBP","period":"monthly","basis":"synthetic","evidence_refs":[e]},
            "utilisation_profile":{"cpu_p95":35,"evidence_refs":[e]},"target_platforms_to_assess":["gcp"],
            "foundation_requirements":["project-vending"],"candidate_evaluations":{}}

def evaluated(w,eligible):
    """Assign fictional reviewed gates and ratings; all non-eligible candidates explicitly fail."""
    w=deepcopy(w);e=w["evidence"][0]["id"]
    for candidate in enumerate_candidates(w,"gcp",CATALOGUE):
        cid,r=candidate["id"],candidate["strategy"]
        gates=list(POLICY["strategy_gates"][r])
        if r not in {"retire","retain"}:gates+=POLICY["common_target_gates"]
        gates+=["requirement:"+q["id"] for q in w["requirements"] if q["mandatory"]]
        gates+=["applicability"]
        # This is purely synthetic: one explicit failed gate is sufficient to exclude.
        ok=cid in eligible
        g={k:{"status":"pass","rationale":"Fictional reviewed evidence for "+k,"evidence_refs":[e]} for k in gates}
        if not ok:
            g[gates[0]]={"status":"fail","rationale":"Fictional option rejected after review","evidence_refs":[e]}
        metrics={k:{"value":eligible[cid],"rationale":"Synthetic comparison rating","evidence_refs":[e]} for k in POLICY["weights"]} if ok else {}
        w["candidate_evaluations"][cid]={"gates":g,"metrics":metrics,"target_components":[{"source_component_id":comp["id"],"target":candidate["label"]+" (synthetic candidate)","evidence_refs":[e]} for comp in w["components"]] if ok else []}
    return w

def review_for(d,cid=None):
    return {"workload_id":d["workload_id"],"input_hash":d["input_hash"],"candidate_id":cid or d["recommended_candidate_id"],
            "reviewer_id":"example-reviewer","reviewed_at":"2026-12-29","evidence_ref":"synthetic-review",
            "rationale":"Fictional review, no execution authority"}
