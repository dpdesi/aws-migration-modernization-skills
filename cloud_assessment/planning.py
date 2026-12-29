"""Dependency-aware move groups and proposed migration waves."""
from __future__ import annotations
from collections import defaultdict
from datetime import date,timedelta
from cloud_assessment.domain import AssessmentError, iso_date, nonempty, number

def _int(v,label,minimum=1):
    if not isinstance(v,int) or isinstance(v,bool) or v<minimum:
        raise AssessmentError(f"{label}: integer >= {minimum} required")
    return v

def _date(v,label):
    d=iso_date(v)
    if d is None:raise AssessmentError(f"{label}: ISO date required")
    return d

def _propagate(blocked, edges, groups):
    # A blocked provider blocks a dependent consumer; repeat until fixed point.
    changed=True
    while changed:
        changed=False
        for consumer,providers in edges.items():
            bad=sorted(p for p in providers if p in blocked)
            if bad and consumer not in blocked:
                blocked[consumer]=[f"blocked prerequisite group(s): {', '.join(bad)}"];changed=True

def _next_window(start,days,blackouts):
    while True:
        end=start+timedelta(days=days-1)
        conflict=next(((a,b) for a,b in blackouts if a<=end and b>=start),None)
        if conflict is None:return start,end
        start=conflict[1]+timedelta(days=1)

def plan_waves(decision_payload:dict, dep_payload:dict, constraints:dict)->dict:
    if not isinstance(decision_payload,dict) or not isinstance(dep_payload,dict) or not isinstance(constraints,dict):
        raise AssessmentError("Decisions, dependencies and constraints must be objects")
    decisions=decision_payload.get("decisions")
    if not isinstance(decisions,list) or not decisions:raise AssessmentError("decisions: non-empty array required")
    if any(not isinstance(d,dict) or not nonempty(d.get("workload_id")) for d in decisions):
        raise AssessmentError("Each decision needs workload_id")
    byid={d["workload_id"]:d for d in decisions}
    if len(byid)!=len(decisions):raise AssessmentError("Duplicate decision workload IDs")
    provisional=constraints.get("allow_provisional") is True
    cap=_int(constraints.get("max_wave_size",8),"max_wave_size")
    team_limits=constraints.get("team_capacity",{})
    tool_limits=constraints.get("tool_capacity",{})
    for label,limits in (("team_capacity",team_limits),("tool_capacity",tool_limits)):
        if not isinstance(limits,dict):raise AssessmentError(f"{label}: object required")
        for k,v in limits.items():_int(v,f"{label}.{k}")
    readiness=constraints.get("foundation_readiness",{})
    if not isinstance(readiness,dict):raise AssessmentError("foundation_readiness must be an object")
    meta=constraints.get("workload_metadata",{})
    if not isinstance(meta,dict):raise AssessmentError("workload_metadata must be an object")
    active={};deferred={};blocked_workloads={}
    for wid,d in byid.items():
        approval=d.get("approval",{})
        status=d.get("status")
        selected=d.get("recommended_candidate_id")
        candidate=next((c for c in d.get("candidates",[]) if c.get("candidate_id")==selected and c.get("eligibility")=="eligible" and c.get("score") is not None),None)
        approved=(status=="approved" and approval.get("status")=="approved" and approval.get("candidate_id")==selected
                  and nonempty(approval.get("reviewer_id")) and nonempty(approval.get("evidence_ref"))
                  and nonempty(d.get("input_hash")) and approval.get("input_hash")==d["input_hash"])
        if candidate is None or not (approved or (provisional and status=="proposed")):
            blocked_workloads[wid]=["no reviewed eligible placement candidate"];continue
        strategy=candidate.get("strategy")
        if d.get("dependency_coverage_confirmed") is not True:
            blocked_workloads[wid]=["decision dependency coverage not confirmed"];continue
        if strategy in {"retain","retire"}:
            deferred[wid]={"strategy":strategy,"approved":approved};continue
        if strategy not in {"rehost","relocate","replatform","repurchase","refactor"}:
            blocked_workloads[wid]=["unknown strategy"];continue
        # Workload and foundation criteria are enforced independently of candidate score.
        missing=[f for f in d.get("foundation_requirements",[]) if readiness.get(f)!="ready"]
        if missing:
            blocked_workloads[wid]=["foundation not ready: "+", ".join(missing)];continue
        facts=meta.get(wid,{})
        if not isinstance(facts,dict):raise AssessmentError(f"workload_metadata.{wid}: object required")
        team=facts.get("team") or d.get("owner_id")
        tool=facts.get("tool")
        units=facts.get("effort_units",1)
        if not nonempty(team) or (team_limits and team not in team_limits):
            blocked_workloads[wid]=["team or supplied team capacity missing"];continue
        if tool_limits and (not nonempty(tool) or tool not in tool_limits):
            blocked_workloads[wid]=["tool or supplied tool capacity missing"];continue
        if not isinstance(units,int) or isinstance(units,bool) or units<1:raise AssessmentError(f"{wid}: positive integer effort_units required")
        days=facts.get("duration_days")
        if days is not None:_int(days,f"{wid}.duration_days")
        deadline=d.get("exit_deadline")
        if deadline is not None:_date(deadline,f"{wid}.exit_deadline")
        active[wid]={"workload_id":wid,"strategy":strategy,"team":team,"tool":tool or strategy,"units":units,
                     "days":days,"deadline":deadline,"criticality":d.get("criticality"),"approved":approved}

    # Explicit atomic move groups. Nothing is automatically grouped merely because it forms a cycle.
    groups={};membership={}
    raw_groups=constraints.get("move_groups",[])
    if not isinstance(raw_groups,list):raise AssessmentError("move_groups must be an array")
    for g in raw_groups:
        if not isinstance(g,dict) or not nonempty(g.get("id")) or not isinstance(g.get("workload_ids"),list) or not g["workload_ids"]:
            raise AssessmentError("Each move group requires id and workload_ids")
        gid=g["id"];members=g["workload_ids"]
        if gid in groups or len(set(members))!=len(members) or any(m not in byid or m in membership for m in members):
            raise AssessmentError("Invalid or overlapping move group")
        for member in members:membership[member]=gid
        groups[gid]={"members":list(members),"atomic":g.get("atomic") is True and nonempty(g.get("cutover_evidence_ref"))}
    for wid in sorted(byid):
        if wid not in membership:
            gid="workload:"+wid
            if gid in groups:raise AssessmentError("Move group id collides with default")
            groups[gid]={"members":[wid],"atomic":True};membership[wid]=gid
    # Include groups containing any active or blocked workload. Pure deferred groups are not waves.
    eligible_groups={k:g for k,g in groups.items() if any(m in active or m in blocked_workloads for m in g["members"])}
    blocked={}
    for gid,g in eligible_groups.items():
        reasons=[]
        for m in g["members"]:
            if m in blocked_workloads: reasons.extend(f"{m}: {r}" for r in blocked_workloads[m])
            elif m in deferred: reasons.append(f"{m}: retained/retired member cannot enter migration group")
        if len(g["members"])>1 and not g["atomic"]:reasons.append("atomic move group needs an agreed cutover evidence reference")
        if reasons:blocked[gid]=reasons
    deps=dep_payload.get("dependencies")
    if not isinstance(deps,list):raise AssessmentError("dependencies must be an array; use [] only after verification")
    # Reconcile supplied graph with dependency evidence retained by the decision.
    # An omitted known edge cannot silently become independent.
    indexed={}
    for d in deps:
        if not isinstance(d,dict):raise AssessmentError("dependency must be an object")
        pair=(d.get("consumer_workload_id",d.get("from")),d.get("provider_workload_id",d.get("to")))
        if not all(nonempty(v) for v in pair):raise AssessmentError("dependency requires consumer and provider IDs")
        if pair in indexed and indexed[pair]!=d:raise AssessmentError(f"Conflicting duplicate dependency {pair}")
        indexed[pair]=d
    for wid,decision in byid.items():
        known=decision.get("dependencies",[])
        if not isinstance(known,list):raise AssessmentError("decision dependencies must be an array")
        for d in known:
            if not isinstance(d,dict) or not nonempty(d.get("provider_workload_id")):
                raise AssessmentError("decision retained an invalid dependency")
            pair=(wid,d["provider_workload_id"])
            if pair not in indexed:
                refs=d.get("evidence_refs",[])
                indexed[pair]={"consumer_workload_id":wid,"provider_workload_id":pair[1],
                    "cutover_constraint":d.get("cutover_constraint","unknown"),
                    "validated":d.get("validated") is True,"evidence_ref":refs[0] if refs else None}
    # Retain dependency edges that reach non-migrating workloads.
    edges=defaultdict(set)
    for d in indexed.values():
        if not isinstance(d,dict):raise AssessmentError("dependency must be an object")
        a=d.get("consumer_workload_id",d.get("from"));b=d.get("provider_workload_id",d.get("to"))
        if not nonempty(a) or not nonempty(b):raise AssessmentError("dependency requires consumer and provider IDs")
        if a not in byid:raise AssessmentError(f"Unknown dependency consumer {a}")
        if a not in active:continue
        ga=membership[a]
        if b not in byid:
            blocked.setdefault(ga,[]).append(f"unknown dependency provider {b}");continue
        kind=d.get("cutover_constraint",d.get("type","unknown"))
        coexist=kind=="coexistent" and d.get("validated") is True and nonempty(d.get("evidence_ref"))
        if b in deferred:
            if deferred[b]["strategy"]=="retire":
                blocked.setdefault(ga,[]).append(f"depends on workload marked for retirement: {b}")
            elif not coexist:
                blocked.setdefault(ga,[]).append(f"retained dependency requires validated coexistence: {b}")
            continue
        if coexist:continue
        if kind!="hard":
            blocked.setdefault(ga,[]).append(f"unresolved cutover constraint: {b}");continue
        gb=membership[b]
        if ga==gb:
            if not groups[ga]["atomic"]:
                blocked.setdefault(ga,[]).append(f"unresolved intra-group dependency: {a} -> {b}")
        else:edges[ga].add(gb)

    def demand(gid):
        items=[active[m] for m in groups[gid]["members"] if m in active]
        team=defaultdict(int);tool=defaultdict(int)
        for d in items:team[d["team"]]+=d["units"];tool[d["tool"]]+=d["units"]
        return len(items),team,tool
    def fits(gid,n,t,l):
        count,tc,lc=demand(gid)
        return n+count<=cap and all(t.get(k,0)+v<=team_limits.get(k,10**18) for k,v in tc.items()) and all(l.get(k,0)+v<=tool_limits.get(k,10**18) for k,v in lc.items())
    for gid in eligible_groups:
        if gid not in blocked and not fits(gid,0,{},{}):
            blocked[gid]=["atomic group exceeds supplied wave capacity"]
    _propagate(blocked,edges,groups)

    start_value=constraints.get("start_date")
    current=_date(start_value,"start_date") if start_value is not None else None
    blackouts=[]
    for b in constraints.get("blackout_windows",[]):
        if not isinstance(b,dict):raise AssessmentError("blackout window must be an object")
        a,z=_date(b.get("start"),"blackout.start"),_date(b.get("end"),"blackout.end")
        if z<a:raise AssessmentError("blackout end precedes start")
        blackouts.append((a,z))
    blackouts.sort()
    pending=set(eligible_groups)-set(blocked);completed=set();waves=[]
    crit={"low":0,"medium":1,"high":2,"critical":3}
    group_items={g:[active[m] for m in groups[g]["members"]] for g in pending}
    group_deadline={g:min((_date(m["deadline"],"exit_deadline") for m in items if m["deadline"]),default=date.max)
                    for g,items in group_items.items()}
    # An urgent consumer makes its prerequisites urgent too. This is a greedy
    # heuristic, not a proof that a feasible or optimal schedule exists.
    priority_deadline=dict(group_deadline)
    changed=True
    while changed:
        changed=False
        for consumer,providers in edges.items():
            if consumer not in priority_deadline:continue
            for provider in providers:
                if provider in priority_deadline and priority_deadline[consumer]<priority_deadline[provider]:
                    priority_deadline[provider]=priority_deadline[consumer];changed=True

    def window(items):
        if current is None or any(m["days"] is None for m in items):return None
        return _next_window(current,max(m["days"] for m in items),blackouts)

    def deadline_conflict(items):
        dates=window(items)
        return dates is not None and any(m["deadline"] and dates[1]>_date(m["deadline"],"exit_deadline") for m in items)

    while pending:
        ready=sorted((g for g in pending if edges[g]<=completed),
                     key=lambda g:(priority_deadline[g],max((crit.get(m["criticality"],3) for m in group_items[g]),default=3),g))
        if not ready:
            # Remaining cycles OR dependencies blocked late. Do not issue a false plan.
            for g in sorted(pending):blocked[g]=["unresolved cycle or unscheduled prerequisite: "+", ".join(sorted(edges[g]-completed))]
            break
        # Reject groups that cannot meet a deadline even alone at the current
        # position, not groups that merely fail when batched with another group.
        late=[g for g in ready if deadline_conflict(group_items[g])]
        if late:
            for g in late:blocked[g]=["exit deadline missed under proposed ordering; review alternative schedules"]
            _propagate(blocked,edges,groups);pending-=set(blocked);continue
        chosen=[];n=0;team={};tool={};members=[]
        for gid in ready:
            if not fits(gid,n,team,tool):continue
            trial=members+group_items[gid]
            if deadline_conflict(trial):continue
            # Do not make a deadline-bearing wave undated merely by adding
            # another group with unknown duration.
            if chosen and current is not None and window(members) is not None and window(trial) is None and any(m["deadline"] for m in trial):continue
            chosen.append(gid);members=trial;count,tc,lc=demand(gid);n+=count
            for k,v in tc.items():team[k]=team.get(k,0)+v
            for k,v in lc.items():tool[k]=tool.get(k,0)+v
        if not chosen:
            # Individual capacity validation should make this unreachable,
            # but the loop must always make progress even if packing changes.
            for g in ready:blocked[g]=["no ready group fits the proposed wave constraints"]
            _propagate(blocked,edges,groups);pending-=set(blocked);continue
        dates=None;duration=None
        if all(m["days"] is not None for m in members):duration=max(m["days"] for m in members)
        if current is not None and duration is not None:
            a,b=window(members)
            dates={"start":a.isoformat(),"end":b.isoformat()};current=b+timedelta(days=1)
        elif current is not None:
            # Unknown duration makes this and all following dates unverified.
            current=None
        wave={"wave_number":len(waves)+1,"move_groups":chosen,"workload_ids":[m["workload_id"] for m in members],
              "prerequisite_groups":sorted(set().union(*(edges[g] for g in chosen))),
              "team_effort_units":team,"tool_effort_units":tool,"duration_days":duration,"dates":dates,
              "planning_status":"proposed_only","execution_authorised":False}
        waves.append(wave);pending-=set(chosen);completed.update(chosen)
    # The order alone does not validate a pilot; it is a review proposal.
    return {"schema_version":"2.0","waves":waves,"deferred":deferred,"blocked_groups":blocked,
            "pilot_candidate_wave":1 if waves else None,"schedule_status":"proposed_only",
            "note":"No wave is execution-authorised. Undated waves do not establish compliance with dates/blackouts. Deadline-aware greedy ordering is not a feasibility proof."}
