---
name: aws-modernization-assessment
description: Methodology and orchestrator skill for modernizing existing AWS workloads. Use this skill whenever the user is evaluating, planning, or executing improvements to workloads already running on AWS — including AWS Well-Architected reviews, right-sizing EC2/RDS/Lambda, EC2-to-Fargate moves, Lambda runtime upgrades, Aurora upgrades, monolith-to-microservices refactoring on AWS, AWS cost optimization beyond simple Savings Plan purchases, technical debt assessments (EOL runtimes, deprecated services like App Runner sunset, classic load balancers), Graviton adoption, App Modernization, or "should we re-architect this AWS workload?" questions. Owns the modernization-assessment phase (move classification, scoring, phased-rollout planning, AWS-to-AWS TCO modeling) and routes execution to specialist skills (aws-serverless, aws-containers, aws-cdk, aws-amplify, aws-transform). Use even when the user hasn't said "modernization" — if they're asking about improving, optimizing, upgrading, or re-architecting an existing AWS workload, this skill applies. Sibling to `aws-migration-assessment` (which covers on-prem-to-AWS migrations); this skill covers everything that's already on AWS.
---

# AWS Modernization Assessment

Owns the modernization-assessment methodology for workloads already running on AWS. Sibling to `aws-migration-assessment` — this one assumes the workload is already in AWS and the question is "what should we do to improve it."

This skill does **not** replace specialist skills for execution. It picks the right modernization move per workload, sequences the work, models AWS-to-AWS TCO, and hands off.

## When to use this skill

Trigger this skill for any of these:

- Choosing a modernization move (right-size, replatform, repurchase, refactor, retire) for an AWS workload
- AWS Well-Architected Tool reviews and follow-up
- Cost optimization beyond simple Savings Plan / Reserved Instance purchases (use `aws-billing-and-cost-management` for those)
- Technical debt assessment: EOL runtimes, deprecated services, sunset products (App Runner, Cloud9), aged engines
- Graviton (ARM) adoption assessment
- EC2 → containers, EC2 → Lambda, monolith → microservices on AWS
- Aurora / RDS engine version upgrades, instance class upgrades
- Compliance / security posture upgrades within AWS

Do **not** use this skill for:

- On-prem to AWS migrations → use `aws-migration-assessment`
- Greenfield architecture → use `aws-solution-architect` or the relevant domain skill
- Pure cost optimization actions (SP/RI purchase, idle-resource cleanup) → `aws-billing-and-cost-management`
- Specialist execution work — once the move is decided, hand off

## The 5 modernization moves

Brownfield AWS workloads don't fit the on-prem-to-cloud 7Rs cleanly. Use these instead:

| Move | One-line definition | Typical execution skill |
|---|---|---|
| **Right-size** | Adjust instance/RDS/EBS/Lambda sizing in place. No code change. | `aws-billing-and-cost-management` (Compute Optimizer) + `aws-cdk` |
| **Replatform** | Swap a service: EC2 → Fargate, self-hosted DB on EC2 → RDS, Classic LB → ALB, ASG → ECS service | `aws-containers`, `aws-cdk` |
| **Repurchase** | Replace self-hosted on AWS with managed AWS or third-party SaaS (self-hosted Kafka → MSK, ELK → OpenSearch) | Service-specific |
| **Refactor** | Re-architect: monolith → microservices, EC2 → Lambda, batch → streaming | `aws-serverless`, `aws-amplify`, `aws-transform`, `aws-containers` |
| **Retire** | Decommission an AWS workload | None — operational task |

Plus an implicit "do nothing yet" — when cost-of-change exceeds benefit-window. Document with re-assessment date.

Note what's NOT here: **Rehost** (already on AWS) and **Relocate** (region/account moves are rare; fold into Replatform).

Full definitions and decision matrices live in `references/modernization_framework.md`.

## Workflow

```
┌─ Single workload modernization ────────────────────────┐
│                                                         │
│  1. AWS-side discovery (discovery_aws.md)               │
│     • Compute Optimizer recommendations                 │
│     • Well-Architected Tool review                      │
│     • Cost Explorer + tagging                           │
│     • CloudWatch Application Signals (deps + perf)      │
│  2. Tech-debt scan (scripts/tech_debt_scorer.py)        │
│  3. Cost-optimizer ingest (scripts/cost_optimizer_summary.py)│
│  4. Run scripts/modernization_recommender.py            │
│  5. Plan phased rollout (phased_rollout.md)             │
│  6. AWS-to-AWS TCO (tco_aws_to_aws.md)                  │
│  7. Route execution to specialist skill                 │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

For multi-workload modernization (cost-optimization sweeps across an account), iterate the single-workload flow per workload and prioritize by impact. Modernization rarely needs a portfolio-wide wave plan — see `aws-migration-assessment` if that scale applies.

Always confirm the recommendation with the user before routing. The recommender is a starting point. Modernization decisions are especially sensitive to team capacity, business roadmap, and whether the workload is on a sunset path (no point modernizing something you'll retire next year).

## Routing to specialist skills

| Outcome | Hand off to |
|---|---|
| Right-size compute | `aws-billing-and-cost-management` (Compute Optimizer-driven changes) + `aws-cdk` for IaC updates |
| Replatform EC2 → Fargate / ECS | `aws-containers` + `aws-cdk` |
| Replatform self-hosted DB → RDS / Aurora | `aws-cdk` + AWS DMS for the data migration |
| Repurchase to managed service | Domain-specific (e.g., Kafka → MSK uses `aws-messaging-and-streaming`) |
| Refactor → serverless | `aws-serverless` |
| Refactor → Amplify Gen2 | `aws-amplify` |
| Refactor → code-level (Java/.NET upgrade) | `aws-transform` |
| Refactor → containers (within-AWS) | `aws-containers` |
| Target-state IaC | `aws-cdk` or `aws-cloudformation` |
| Diagrams (current vs target architecture) | `drawio` |
| Cost charts (before/after) | `xlsx` |
| Cutover patterns within AWS | See `phased_rollout.md` (this skill) — for full migration cutover patterns reference, see `aws-migration-assessment`/`cutover_playbooks.md` |

## Reference files

| File | Read when |
|---|---|
| `references/modernization_framework.md` | Need full move definitions, when to pick each |
| `references/decision_trees.md` | Per-archetype: which move applies to a web app / DB / batch / container? |
| `references/discovery_aws.md` | Setting up AWS-side discovery (Config, Compute Optimizer, WA Tool, Cost Explorer, CloudWatch) |
| `references/tech_debt_signals.md` | Identifying aged components (EOL runtimes, deprecated services, Graviton adoption) |
| `references/phased_rollout.md` | Designing in-place rollouts (weighted target groups, alias shifting, blue/green within AWS) |
| `references/tco_aws_to_aws.md` | Modeling current-AWS vs target-AWS cost (different from migration TCO) |

## Scripts

All scripts read JSON from `--input <file>` or stdin and write JSON to stdout.

| Script | Input | Output |
|---|---|---|
| `scripts/modernization_recommender.py` | One AWS workload's attributes (current state) | Top move + alternatives + per-move scores + rationale |
| `scripts/tech_debt_scorer.py` | List of components with versions / service names | Tech-debt score per component, EOL warnings, urgency |
| `scripts/cost_optimizer_summary.py` | Compute Optimizer JSON export (or simplified summary) | Ranked recommendations by savings impact |

## Anti-patterns

- **Modernizing what you'll retire.** Confirm 12-month roadmap before investing in modernization. Saves 6 months of wasted refactor work per workload.
- **Refactor-by-default.** Refactor is the highest-cost move. Start with right-size and replatform. Only refactor when there's a quantified business benefit (agility, scale, cost-at-scale).
- **Cost-only framing.** Modernization isn't only about cost. Operational debt (EOL runtimes), security posture, and team capability matter too. The recommender weights these.
- **Big-bang in-place changes.** Even "in-place" changes need phased rollouts: weighted target groups, alias traffic shifting, canary cohorts. Don't trust "I'll just bump the instance type at 2am."
- **Ignoring Graviton.** ARM is 20–40% cheaper for compute on most modern languages. If the recommender doesn't see Graviton in the architecture, ask why.
- **Skipping Compute Optimizer.** AWS already runs the analysis. Use it as the starting point — don't re-derive from scratch.
