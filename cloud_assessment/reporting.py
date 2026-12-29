"""Format decision and wave records without altering their decisions."""
from cloud_assessment.domain import AssessmentError

def escape(value):
    return str(value if value is not None else "Unknown").replace("|","\\|").replace("\n"," ").replace("\r"," ").replace("<","&lt;").replace(">","&gt;")

def report(payload,format_="markdown"):
    if format_=="mermaid":
        if "waves" not in payload:
            raise AssessmentError("Mermaid output requires a wave plan")
        lines=["flowchart LR"]
        by_group={}
        for wave in payload["waves"]:
            i=wave["wave_number"];node=f"wave_{i}"
            # Avoid interpolating untrusted display labels into Mermaid syntax.
            lines.append(f'    {node}["Wave {i}: {len(wave["workload_ids"])} workloads"]')
            for group in wave["move_groups"]:by_group[group]=node
        for wave in payload["waves"]:
            node=f"wave_{wave['wave_number']}"
            for prior in sorted({by_group[g] for g in wave["prerequisite_groups"] if g in by_group}):
                if prior!=node:lines.append(f"    {prior} --> {node}")
        return "\n".join(lines)
    if "decisions" in payload:
        lines=["# Workload placement assessment","",f"Policy: {escape(payload.get('policy_version'))}","",
               "| Workload | Status | Recommended candidate |","|---|---|---|"]
        for d in payload["decisions"]:
            lines.append("| "+" | ".join(escape(d.get(k)) for k in ("workload_id","status","recommended_candidate_id"))+" |")
        for d in payload["decisions"]:
            lines+=["",f"## {escape(d.get('workload_id'))}","",
                    "| Candidate | Strategy | Eligibility | Score |","|---|---|---|---|"]
            for c in d.get("candidates",[]):
                lines.append("| "+" | ".join(escape(c.get(k)) for k in ("candidate_id","strategy","eligibility","score"))+" |")
            gaps=d.get("evidence_required",[])
            if gaps:lines+=["","Evidence required:"]+["- "+escape(x) for x in gaps]
        lines+=["","Proposed assessments are not execution authority."]
        return "\n".join(lines)
    if "waves" in payload:
        lines=["# Proposed migration waves","","| Wave | Workloads | Dates |","|---|---|---|"]
        for w in payload["waves"]:
            lines.append(f"| {w['wave_number']} | {escape(', '.join(w['workload_ids']))} | {escape(w.get('dates'))} |")
        if payload.get("blocked_groups"):
            lines+=["","## Blocked groups"]
            for g,why in payload["blocked_groups"].items():lines.append("- "+escape(g)+": "+escape("; ".join(why)))
        return "\n".join(lines)+"\n\nNo wave is execution-authorised."
    raise AssessmentError("Report requires assessment or wave output")
