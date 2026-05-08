---
name: aws-migration-assessment
description: Methodology and orchestrator skill for AWS migration projects. Use this skill whenever the user is planning, scoping, or executing a migration to AWS — including discussions of the 7Rs framework (Retire, Retain, Rehost, Relocate, Repurchase, Replatform, Refactor), Migration Acceleration Program (MAP), Migration Readiness Assessment (MRA), portfolio assessment, application discovery, wave planning, lift-and-shift, on-prem to cloud, data center exit, or "should we move X to AWS?" questions. Owns the assessment phase (workload classification, R recommendation, wave sequencing, TCO modeling, cutover planning) and routes execution to specialist skills (aws-serverless for refactor-to-serverless, aws-containers for replatform to ECS/Fargate, aws-cdk/aws-cloudformation for target-state IaC, aws-iam for landing zone, aws-billing-and-cost-management for cost tracking). Use even when the user hasn't literally said "migration" — if they're evaluating moving an existing system to AWS, choosing between rehosting and rewriting, or asking "what's the right way to bring this workload to AWS," this skill applies.
---

# AWS Migration Assessment

Owns the assessment-phase methodology for AWS migrations and routes execution to specialist skills. Built around the AWS 7Rs framework, MAP/MRA, and standard portfolio-rationalization practice.

This skill does **not** replace specialist skills for execution. It picks the right strategy per workload, sequences waves, models TCO, and hands off.

## When to use this skill

Trigger this skill for any of these:

- Choosing a migration strategy (the "which R" question)
- Portfolio assessment across many applications
- Wave planning and cutover sequencing
- TCO comparison (on-prem vs AWS target)
- MAP / MRA preparation
- Pre-migration discovery and dependency mapping
- Greenfield-vs-brownfield decisions where the brownfield system already exists

Do **not** use this skill for:

- Pure greenfield AWS architecture (use `aws-solution-architect` or the relevant domain skill)
- Specialist execution work — once the R is decided, hand off

## Workflow

The default flow is single-workload OR portfolio. **Discovery comes first** for any portfolio of more than ~5 workloads — see `references/discovery.md`.

```
┌─ Single workload ──────────────────────────────────────┐
│                                                         │
│  1. Gather attributes (decision_trees.md)              │
│  2. Validate inventory (scripts/inventory_validator.py) │
│  3. Run scripts/seven_rs_recommender.py                 │
│  4. Read seven_rs_framework.md for the recommended R    │
│  5. Estimate TCO with scripts/tco_compare.py            │
│  6. Route execution to specialist skill                 │
│                                                         │
└─────────────────────────────────────────────────────────┘

┌─ Portfolio (>1 workload) ──────────────────────────────┐
│                                                         │
│  0. DISCOVERY (discovery.md)                            │
│     • Pick tool (ADS / CMDB / Strategy Recs)            │
│     • Collect (2–6 weeks runtime)                       │
│     • Normalize to schema                               │
│     • Validate (scripts/inventory_validator.py)         │
│     • Stakeholder interviews to fill gaps               │
│       (assets/discovery_interview.md)                   │
│  1. Run seven_rs_recommender.py per workload            │
│  2. Map dependencies                                    │
│  3. Run scripts/wave_planner.py                         │
│  4. Read cutover_playbooks.md for execution patterns    │
│  5. TCO with scripts/tco_compare.py at portfolio level  │
│  6. Route each wave to specialist skills                │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

Always confirm the recommendation with the user before routing — the recommender is a starting point, not a verdict. Ask about constraints the script can't see: contractual lock-in, team skills, political pressure, regulatory deadlines.

## The 7Rs at a glance

| R | One-line definition | Typical execution skill |
|---|---|---|
| **Retire** | Decommission. Workload has no users / no value / superseded. | None — operational task |
| **Retain** | Keep on-prem (revisit later). Regulatory, latency, or cost reasons. | None — re-assess in 6–12 months |
| **Rehost** | Lift-and-shift VMs to EC2. No code change. | `aws-migration-rehost` (future) — uses AWS MGN |
| **Relocate** | Move VMs to VMware Cloud on AWS. Same hypervisor. | `aws-migration-rehost` (future) |
| **Repurchase** | Drop and replace with SaaS or AWS-native service. | Domain-specific (e.g., Salesforce, Workday) |
| **Replatform** | Lift, tinker, shift. Small optimizations during the move (RDS instead of self-hosted DB, ALB instead of HAProxy). | `aws-containers`, `aws-cdk`, `aws-database-migration` (future) |
| **Refactor** | Re-architect for cloud-native. Significant code change. | `aws-serverless`, `aws-amplify`, `aws-containers`, `aws-transform` |

Full definitions, when-to-pick-each, and the decision matrix live in `references/seven_rs_framework.md`.

## Routing to specialist skills

Once an R is decided, hand off:

| Outcome of assessment | Hand off to |
|---|---|
| Refactor → serverless | `aws-serverless` |
| Refactor → full-stack on Amplify | `aws-amplify` |
| Refactor → code-level upgrade (Java, .NET, Spring) | `aws-transform` |
| Replatform → containers | `aws-containers` |
| Replatform → managed DB | `aws-database-migration` (future) — for now use `aws-cdk` + AWS DMS docs |
| Rehost / Relocate | `aws-migration-rehost` (future) — for now use AWS MGN docs |
| Target-state IaC | `aws-cdk` or `aws-cloudformation` |
| Landing zone / multi-account | `aws-iam` (cross-account roles), Control Tower docs |
| TCO tracking post-migration | `aws-billing-and-cost-management` |
| **Diagrams** (wave timelines, dependency graphs, cutover sequences) | **`drawio`** |
| **Charts** (TCO curves, R-mix, cost breakdown) | **`xlsx`** |

When routing, summarize the assessment outcome in 3–5 lines and pass it as context to the specialist skill so the user doesn't have to repeat themselves.

## Diagrams to produce

Migration plans are stakeholder-facing artifacts. The right diagram at the right phase is often what gets buy-in. This skill **does not render diagrams** — it generates the source (mermaid syntax, CSV) and hands off to `drawio` or `xlsx`.

| Phase | Diagram | Generator | Renderer |
|---|---|---|---|
| Discovery | Portfolio dependency graph (who calls whom) | `wave_planner.py --format depgraph` | `drawio` (mermaid input) |
| Assessment | R-mix breakdown (count or % per R across portfolio) | Manual or `xlsx` | `xlsx` |
| Wave planning | Wave timeline / Gantt | `wave_planner.py --format gantt` | `drawio` (mermaid input) |
| Wave planning | Both gantt + depgraph at once | `wave_planner.py --format mermaid` | `drawio` |
| Per-workload | Target-state architecture | The execution skill (`aws-serverless`, `aws-containers`) | `drawio` |
| Cutover | Sequence diagram (cutover-day actor/system swimlanes) | Hand-write mermaid `sequenceDiagram` | `drawio` |
| Cutover | Rollback decision flow (state diagram) | Hand-write mermaid `stateDiagram` | `drawio` |
| TCO | Cumulative cost curve over 36 months (on-prem vs AWS) with break-even marker | Convert `tco_compare.py` output to xlsx | `xlsx` (line chart) |

**Workflow when a diagram is wanted:**

1. Run the relevant script with `--format mermaid` (or hand-write the mermaid).
2. Hand the output to the `drawio` skill via `mcp__drawio__open_drawio_mermaid` for rendering.
3. Iterate on the rendered diagram with the user.

Don't try to render diagrams from this skill directly — keep the boundary clean.

## Reference files

Read these as needed — most assessments don't need all of them:

| File | Read when |
|---|---|
| `references/discovery.md` | Starting a new portfolio assessment — discovery comes first |
| `references/seven_rs_framework.md` | Need full R definitions, trade-offs, common mistakes |
| `references/decision_trees.md` | Workload attributes are unclear or user wants to see "why this R" walked through |
| `references/portfolio_assessment.md` | Multi-workload migration, inventory schema, MAP/MRA |
| `references/wave_planning.md` | Sequencing waves, blast-radius analysis, dependency-driven ordering |
| `references/tco_modeling.md` | Building or interpreting a TCO comparison |
| `references/cutover_playbooks.md` | Designing the actual switch-over (DNS, dual-write, rollback) |
| `assets/discovery_interview.md` | Running stakeholder interviews to fill inventory gaps |

## Scripts

All scripts read JSON from `--input <file>` or stdin and write JSON to stdout. They have CLI `--help`. Use them — don't reinvent the scoring logic inline.

| Script | Input | Output |
|---|---|---|
| `scripts/seven_rs_recommender.py` | One workload's attributes | Top R + alternatives + per-R scores + rationale |
| `scripts/wave_planner.py` | Inventory + dependency edges | Ordered waves with rationale |
| `scripts/tco_compare.py` | On-prem cost components + target AWS services | 3-yr TCO with line-item delta |

Run with `python <script>.py --help` to see the input schema, or read the docstring at the top of each script.

## Anti-patterns

- **Picking an R from gut feel.** Always run the recommender even if the answer seems obvious — the rationale is what convinces stakeholders.
- **Refactor-everything bias.** Refactor is the most expensive R. The recommender weights cost-to-migrate explicitly. If you find yourself recommending Refactor for >30% of a portfolio, re-check.
- **Wave planning by team, not by dependency.** Teams want to migrate "their" apps together. Dependencies don't care. The wave planner orders by dependency edges first, then heuristics like blast-radius and business-criticality.
- **TCO without fully-loaded on-prem cost.** Hardware + power + cooling + space + ops headcount + license + downtime cost. Missing any of these makes AWS look artificially expensive (or cheap). See `tco_modeling.md`.
- **Skipping discovery.** "We know our apps" is almost always wrong at >20 workloads. Use AWS Application Discovery Service or Migration Hub Strategy Recommendations.
