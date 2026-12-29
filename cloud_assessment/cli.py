"""Offline command-line interface."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

from cloud_assessment import __version__
from cloud_assessment.domain import AssessmentError,PLATFORMS,validate_inventory
from cloud_assessment.providers import normalize_csv,normalize_json
from cloud_assessment.providers.signals import import_signals
from cloud_assessment.decision import assess_inventory,record_review,validate_policy
from cloud_assessment.economics import compare_cost
from cloud_assessment.planning import plan_waves
from cloud_assessment.modernization import assess_modernization
from cloud_assessment.foundation import assess_foundation
from cloud_assessment.reporting import report

ROOT=Path(__file__).resolve().parent.parent

def read_json(path):
    if path in (None,"-"):
        return json.load(sys.stdin)
    with open(path,encoding="utf-8") as f:return json.load(f)

def emit(data,path=None):
    s=data if isinstance(data,str) else json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)
    if path:
        with open(path,"w",encoding="utf-8") as f:f.write(s+"\n")
    else:print(s)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version",action="version",version=__version__)
    sub=p.add_subparsers(dest="cmd",required=True)
    def io(s):
        s.add_argument("--input",default="-");s.add_argument("--output")
    def policy(s):
        s.add_argument("--policy",required=True,help="Explicit policy document with assessment date")
    n=sub.add_parser("normalize",help="Import curated JSON or CSV; no provider calls");io(n)
    n.add_argument("--source",required=True,choices=sorted(PLATFORMS));n.add_argument("--format",choices=["json","csv"],default="json");n.add_argument("--mapping")
    si=sub.add_parser("normalize-signals",help="Import reviewed provider optimisation observations");io(si);si.add_argument("--source",required=True,choices=sorted(PLATFORMS));si.add_argument("--inventory",required=True)
    v=sub.add_parser("validate");io(v);policy(v)
    a=sub.add_parser("assess");io(a);policy(a)
    a.add_argument("--target",required=True,choices=["aws","gcp"]);a.add_argument("--catalogue",default=str(ROOT/"references/v2/target_catalog.json"))
    a.add_argument("--prior",help="Prior assessment, to detect stale approval")
    x=sub.add_parser("record-review",help="Record externally approved human review evidence; no execution");io(x);x.add_argument("--review",required=True)
    c=sub.add_parser("compare-cost");io(c)
    w=sub.add_parser("plan-waves");io(w);w.add_argument("--dependencies",required=True);w.add_argument("--constraints",required=True);w.add_argument("--foundation",help="Optional foundation assessment output")
    m=sub.add_parser("modernize");io(m);policy(m)
    f=sub.add_parser("assess-foundation");io(f);policy(f)
    r=sub.add_parser("report");io(r);r.add_argument("--format",choices=["markdown","mermaid"],default="markdown")
    args=p.parse_args(argv)
    try:
        code=0
        if args.cmd=="normalize":
            if args.format=="csv":
                mapping=read_json(args.mapping) if args.mapping else None
                if args.input=="-":data=normalize_csv(sys.stdin,args.source,mapping)
                else:
                    with open(args.input,encoding="utf-8-sig",newline="") as handle:data=normalize_csv(handle,args.source,mapping)
            else:data=normalize_json(read_json(args.input),args.source)
            if data["import_issues"]:code=3
        else:
            payload=read_json(args.input)
            if args.cmd=="normalize-signals":
                data=import_signals(read_json(args.inventory),payload,args.source)
                if data["import_issues"]:code=3
            elif args.cmd=="validate":
                pol=read_json(args.policy);validate_policy(pol);data=validate_inventory(payload,pol)
                if not data["valid"]:code=2
                elif not data["ready"]:code=3
            elif args.cmd=="assess":
                data=assess_inventory(payload,args.target,read_json(args.policy),read_json(args.catalogue),read_json(args.prior) if args.prior else None)
                if any(d["status"]=="invalid_input" for d in data["decisions"]):code=2
                elif any(d["status"] not in {"proposed","approved"} for d in data["decisions"]):code=3
            elif args.cmd=="record-review":
                review=read_json(args.review)
                if "decisions" in payload:
                    matches=[i for i,d in enumerate(payload["decisions"]) if d.get("workload_id")==review.get("workload_id")]
                    if len(matches)!=1:raise AssessmentError("Review must match exactly one decision")
                    payload["decisions"][matches[0]]=record_review(payload["decisions"][matches[0]],review);data=payload
                else:data=record_review(payload,review)
            elif args.cmd=="compare-cost":data=compare_cost(payload)
            elif args.cmd=="plan-waves":
                constraints=read_json(args.constraints)
                if args.foundation:
                    f=read_json(args.foundation)
                    constraints["foundation_readiness"]=f["foundation_readiness"]
                data=plan_waves(payload,read_json(args.dependencies),constraints)
                if data["blocked_groups"]:code=3
            elif args.cmd=="modernize":
                data=assess_modernization(payload,read_json(args.policy))
                if any(r["status"]=="invalid_input" for r in data["results"]):code=2
                elif any(r["status"]=="needs_evidence" for r in data["results"]):code=3
            elif args.cmd=="assess-foundation":
                data=assess_foundation(payload,read_json(args.policy))
                if any(v!="ready" for v in data["foundation_readiness"].values()):code=3
            else:data=report(payload,args.format)
        emit(data,args.output)
        return code
    except (AssessmentError,ValueError,KeyError,TypeError,OSError) as error:
        print(f"assessment error: {error}",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
