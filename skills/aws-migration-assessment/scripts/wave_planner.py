#!/usr/bin/env python3
"""
Build a wave plan from an inventory + dependency graph.

Reads JSON from --input or stdin and writes a wave plan to stdout. Sequences
workloads using dependency-aware topological order with tie-breaking by
business criticality, blast radius, and cost.

INPUT SCHEMA:
{
  "max_wave_size": 8,                          # optional, default 8
  "blackout_windows": [                        # optional
    {"name": "year-end", "months": [11, 12]}
  ],
  "workloads": [
    {
      "id": "app-001",
      "name": "Customer Portal",
      "recommended_r": "replatform",
      "business_criticality": "high",
      "annual_onprem_cost_usd": 142000,
      "deployment_target": "vm"
    }
  ],
  "dependencies": [
    {"from": "app-001", "to": "app-002"}        # app-001 depends on app-002 (002 first)
  ]
}

USAGE:
  python wave_planner.py --input portfolio.json --pretty
  python wave_planner.py --input portfolio.json --format mermaid       # gantt + graph
  python wave_planner.py --input portfolio.json --format gantt         # just gantt
  python wave_planner.py --input portfolio.json --format depgraph      # just dependency graph

The mermaid output is meant to be handed to the `drawio` skill (which has
mcp__drawio__open_drawio_mermaid) for rendering — this script does NOT render
diagrams itself, by design.
"""

import argparse
import json
import sys
from collections import defaultdict
from typing import Any, Dict, List


CRIT_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def topological_layers(workloads: List[Dict[str, Any]], deps: List[Dict[str, str]]) -> List[List[str]]:
    """Return workloads grouped into layers where layer N has no dependencies on layer >= N."""
    ids = {w["id"] for w in workloads}
    indegree: Dict[str, int] = {wid: 0 for wid in ids}
    children: Dict[str, List[str]] = defaultdict(list)

    for dep in deps:
        # "from depends on to" → "to" must come first → edge to → from
        a, b = dep["from"], dep["to"]
        if a in ids and b in ids:
            children[b].append(a)
            indegree[a] += 1

    layers: List[List[str]] = []
    remaining = dict(indegree)
    queue = [wid for wid, d in remaining.items() if d == 0]

    while queue:
        layer = sorted(queue)
        layers.append(layer)
        next_q: List[str] = []
        for wid in layer:
            for child in children[wid]:
                remaining[child] -= 1
                if remaining[child] == 0:
                    next_q.append(child)
        queue = next_q

    if sum(len(l) for l in layers) != len(ids):
        # Cycle present — break it by adding all remaining workloads to a final layer
        placed = {wid for layer in layers for wid in layer}
        leftover = sorted(ids - placed)
        if leftover:
            layers.append(leftover)
    return layers


def tie_break_sort(workload_ids: List[str], by_id: Dict[str, Dict[str, Any]]) -> List[str]:
    """Order workloads within a layer to favor low-criticality, low-cost first."""
    def key(wid: str):
        w = by_id[wid]
        crit = CRIT_RANK.get(w.get("business_criticality", "medium"), 1)
        cost = w.get("annual_onprem_cost_usd", 0) or 0
        return (crit, cost, wid)  # low crit + low cost first
    return sorted(workload_ids, key=key)


def pack_into_waves(ordered_ids: List[str], by_id: Dict[str, Dict[str, Any]], max_size: int) -> List[List[str]]:
    """Pack workloads into waves of max_size, keeping same-R workloads together when possible."""
    waves: List[List[str]] = []
    current: List[str] = []
    current_r: str = ""

    for wid in ordered_ids:
        r = by_id[wid].get("recommended_r", "rehost")
        # Start a new wave if at capacity, OR if R changes and we already have items
        if len(current) >= max_size or (current and r != current_r):
            waves.append(current)
            current = [wid]
            current_r = r
        else:
            current.append(wid)
            current_r = r
    if current:
        waves.append(current)
    return waves


def build_plan(payload: Dict[str, Any]) -> Dict[str, Any]:
    workloads = payload.get("workloads", [])
    deps = payload.get("dependencies", [])
    max_wave_size = payload.get("max_wave_size", 8)
    by_id: Dict[str, Dict[str, Any]] = {w["id"]: w for w in workloads}

    # Skip Retire and Retain — they don't go into migration waves
    active_workloads = [w for w in workloads if w.get("recommended_r") not in {"retire", "retain"}]
    active_ids = {w["id"] for w in active_workloads}
    active_deps = [d for d in deps if d["from"] in active_ids and d["to"] in active_ids]

    layers = topological_layers(active_workloads, active_deps)
    ordered: List[str] = []
    for layer in layers:
        ordered.extend(tie_break_sort(layer, by_id))

    waves = pack_into_waves(ordered, by_id, max_wave_size)

    # Build foundation wave (synthetic — no workloads, just a reminder)
    plan = {
        "foundation_wave": {
            "wave_number": 0,
            "purpose": "Landing zone, IAM, networking, observability, IaC standards. Must complete before workload waves.",
            "workloads": [],
            "duration_estimate_weeks": 6,
        },
        "pilot_wave": None,
        "waves": [],
        "deferred": {
            "retire": [w["id"] for w in workloads if w.get("recommended_r") == "retire"],
            "retain": [w["id"] for w in workloads if w.get("recommended_r") == "retain"],
        },
    }

    # Mark first wave as pilot
    for i, wave in enumerate(waves, start=1):
        wave_entry = {
            "wave_number": i,
            "is_pilot": i == 1,
            "workloads": wave,
            "primary_r": _dominant_r(wave, by_id),
            "duration_estimate_weeks": _estimate_duration(wave, by_id),
            "rationale": _wave_rationale(i, wave, by_id),
        }
        plan["waves"].append(wave_entry)
        if i == 1:
            plan["pilot_wave"] = wave_entry["wave_number"]

    plan["summary"] = {
        "total_workloads": len(workloads),
        "total_active_waves": len(waves),
        "retired": len(plan["deferred"]["retire"]),
        "retained": len(plan["deferred"]["retain"]),
        "estimated_total_weeks": (
            plan["foundation_wave"]["duration_estimate_weeks"]
            + sum(w["duration_estimate_weeks"] for w in plan["waves"])
        ),
    }
    return plan


def _dominant_r(wave: List[str], by_id: Dict[str, Dict[str, Any]]) -> str:
    counts: Dict[str, int] = defaultdict(int)
    for wid in wave:
        counts[by_id[wid].get("recommended_r", "rehost")] += 1
    return max(counts.items(), key=lambda kv: kv[1])[0] if counts else "rehost"


def _estimate_duration(wave: List[str], by_id: Dict[str, Dict[str, Any]]) -> int:
    # Rough heuristic: weeks based on dominant R
    r = _dominant_r(wave, by_id)
    weeks_by_r = {
        "rehost": 3,
        "relocate": 3,
        "replatform": 4,
        "repurchase": 6,
        "refactor": 10,
    }
    base = weeks_by_r.get(r, 4)
    # Add a week if wave has >5 workloads
    if len(wave) > 5:
        base += 1
    return base


def _wave_rationale(num: int, wave: List[str], by_id: Dict[str, Dict[str, Any]]) -> str:
    r = _dominant_r(wave, by_id)
    if num == 1:
        return f"Pilot wave: low-risk {r} workloads to validate runbooks and team capacity."
    return f"{r.capitalize()} wave with {len(wave)} workloads sharing the same migration tooling."


def render_gantt(plan: Dict[str, Any], by_id: Dict[str, Dict[str, Any]]) -> str:
    """Emit a mermaid `gantt` of foundation + waves. Hand off to drawio for rendering."""
    lines = [
        "gantt",
        "    title AWS Migration Plan",
        "    dateFormat  YYYY-MM-DD",
        "    axisFormat  %b %Y",
    ]
    # Foundation
    fw = plan["foundation_wave"]
    lines.append("    section Foundation")
    lines.append(f"    Landing zone, IAM, networking :foundation, 2026-01-01, {fw['duration_estimate_weeks']}w")

    prev_anchor = "foundation"
    for wave in plan["waves"]:
        section = "Pilot" if wave.get("is_pilot") else f"Wave {wave['wave_number']}"
        lines.append(f"    section {section}")
        for wid in wave["workloads"]:
            name = by_id.get(wid, {}).get("name", wid)
            # Sanitize name for mermaid (no colons in label)
            safe = name.replace(":", "-")
            tag = f"w{wave['wave_number']}_{wid.replace('-', '_')}"
            lines.append(f"    {safe} :{tag}, after {prev_anchor}, {wave['duration_estimate_weeks']}w")
        # Anchor next wave to the first task of this wave's last entry — simpler: anchor to wave-level tag
        wave_anchor = f"w{wave['wave_number']}_anchor"
        lines.append(f"    Wave {wave['wave_number']} cutover :milestone, {wave_anchor}, after {prev_anchor}, {wave['duration_estimate_weeks']}w")
        prev_anchor = wave_anchor

    return "\n".join(lines)


def render_dep_graph(plan: Dict[str, Any], by_id: Dict[str, Dict[str, Any]], deps: List[Dict[str, str]]) -> str:
    """Emit a mermaid `graph LR` of the portfolio with wave subgraphs. Hand off to drawio."""
    lines = ["graph LR"]
    placed: set = set()
    for wave in plan["waves"]:
        lines.append(f"    subgraph Wave{wave['wave_number']}[\"Wave {wave['wave_number']}{' (Pilot)' if wave.get('is_pilot') else ''}\"]")
        for wid in wave["workloads"]:
            name = by_id.get(wid, {}).get("name", wid)
            node_id = wid.replace("-", "_")
            safe = name.replace("\"", "'")
            lines.append(f"        {node_id}[\"{safe}\"]")
            placed.add(wid)
        lines.append("    end")

    # Deferred (retire / retain) shown outside waves
    deferred_ids = plan["deferred"]["retire"] + plan["deferred"]["retain"]
    if deferred_ids:
        lines.append("    subgraph Deferred[\"Retire / Retain\"]")
        for wid in deferred_ids:
            name = by_id.get(wid, {}).get("name", wid)
            node_id = wid.replace("-", "_")
            r = by_id.get(wid, {}).get("recommended_r", "")
            safe = f"{name} ({r})".replace("\"", "'")
            lines.append(f"        {node_id}[\"{safe}\"]")
        lines.append("    end")

    # Edges: "A depends on B" → arrow B --> A (B must come first)
    for d in deps:
        a = d["from"].replace("-", "_")
        b = d["to"].replace("-", "_")
        lines.append(f"    {b} --> {a}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="Path to portfolio JSON (or omit for stdin)")
    ap.add_argument("--pretty", action="store_true", help="Pretty-print output (json format only)")
    ap.add_argument(
        "--format",
        choices=["json", "mermaid", "gantt", "depgraph"],
        default="json",
        help="Output format. mermaid emits both gantt + depgraph separated by '---'.",
    )
    args = ap.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            payload = json.load(f)
    else:
        payload = json.load(sys.stdin)

    plan = build_plan(payload)
    by_id: Dict[str, Dict[str, Any]] = {w["id"]: w for w in payload.get("workloads", [])}
    deps = payload.get("dependencies", [])

    if args.format == "json":
        print(json.dumps(plan, indent=2 if args.pretty else None))
    elif args.format == "gantt":
        print(render_gantt(plan, by_id))
    elif args.format == "depgraph":
        print(render_dep_graph(plan, by_id, deps))
    elif args.format == "mermaid":
        print("%% Gantt — hand to drawio via mcp__drawio__open_drawio_mermaid")
        print(render_gantt(plan, by_id))
        print("\n---\n")
        print("%% Dependency graph — hand to drawio")
        print(render_dep_graph(plan, by_id, deps))
    return 0


if __name__ == "__main__":
    sys.exit(main())
