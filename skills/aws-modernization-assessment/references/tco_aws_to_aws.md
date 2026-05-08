# AWS-to-AWS TCO Modeling

Modernization TCO is different from migration TCO: there's no on-prem source, no migration capex, but there are real costs that the migration model misses (in-place dual-running on AWS, refactor labor, retraining). This file covers the AWS-to-AWS comparison.

## Contents

- [What's different from migration TCO](#whats-different-from-migration-tco)
- [Current-AWS cost components](#current-aws-cost-components)
- [Target-AWS cost components](#target-aws-cost-components)
- [Modernization one-time costs](#modernization-one-time-costs)
- [Sensitivity factors](#sensitivity-factors)
- [Output framing](#output-framing)

---

## What's different from migration TCO

| Aspect | Migration TCO (on-prem→AWS) | Modernization TCO (AWS→AWS) |
|---|---|---|
| Source cost | Fully-loaded on-prem (hardware, ops, license, space, downtime) | Current AWS bill (already in CUR) |
| Target cost | New AWS architecture | New AWS architecture |
| Capex | High (migration tooling, partner) | Low to medium (mostly labor) |
| Dual-running | On-prem + AWS during cutover | Old AWS resources + new AWS resources during phased rollout |
| Migration risk premium | Significant — first time on AWS | Lower — team already operates AWS |
| Operational savings | Major (eliminating data center ops) | Smaller, focused (e.g., eliminating Kafka cluster ops) |

The biggest practical difference: **current AWS cost is already known precisely** from CUR. You don't need to estimate it. That makes modernization TCO more accurate than migration TCO at the start.

---

## Current-AWS cost components

Pull from Cost Explorer or CUR, scoped to the workload via tags (`Workload` or per-stack tags):

| Component | Source |
|---|---|
| Compute (EC2, Fargate, Lambda) | CUR `service` filter, scoped by tag |
| Storage (EBS, S3, EFS, FSx) | Same |
| Database (RDS, Aurora, DynamoDB, ElastiCache) | Same |
| Networking (NAT, Transit Gateway, ALB, Direct Connect) | Same |
| Egress | CUR `usage_type` filter for `DataTransfer-Out` |
| Observability (CloudWatch, X-Ray) | Same |
| Security (GuardDuty, KMS, Secrets Manager) | Same |
| Backup (AWS Backup, RDS snapshots) | Same |
| Support charges | If allocating per-workload, prorate by spend |

**Important**: include the Savings Plan / RI savings allocated to this workload. The CUR `pricing/term` and `lineItem/UsageAmount` give the on-demand-equivalent rate; current effective cost is what's actually billed (`lineItem/NetUnblendedCost`).

**Operational cost** is harder to attribute to a single workload but real:
- Engineer time spent operating the workload (paging, patching, performance tuning)
- Incident time during outages
- Capacity planning effort

A rough rule: 0.25 FTE per "self-managed-on-EC2 service" the workload depends on. Subtract this when modernizing to managed equivalents.

---

## Target-AWS cost components

Same line items as current, modeled for the target architecture. Where the recommender suggests:

| Move | Cost-modeling adjustments |
|---|---|
| Right-size compute | Compute bill drops by ~20–35% (Compute Optimizer estimate) |
| Add Graviton | Additional ~20% off compute; runtime cost drop sometimes from faster execution |
| EC2 → Fargate | Compute bill changes shape (no idle EC2); add per-task overhead but lose ASG slack |
| Self-hosted DB → RDS / Aurora | Compute drops, RDS line item appears; Multi-AZ adds ~2x DB cost vs single-AZ on EC2 |
| Lambda right-size memory | Often counter-intuitive: more memory = lower cost via faster runtime |
| Self-hosted Kafka → MSK Serverless | Compute drops to zero; MSK line item typically lower |

**Watch for**: NAT Gateway data processing charges — moving services into VPC sometimes increases NAT cost. Compensate with VPC endpoints for S3, DynamoDB, and other AWS services.

---

## Modernization one-time costs

| Component | Typical scale per workload |
|---|---|
| **Right-size only** | $1K–10K (engineer time to validate + roll out) |
| **Replatform** (EC2 → Fargate, EC2 → RDS) | $20K–150K (containerize, IaC, data migration if applicable) |
| **Repurchase** (self-hosted → managed/SaaS) | $30K–500K (data migration is the bulk) |
| **Refactor** (monolith → microservices, EC2 → Lambda) | $100K–2M+ |
| **Retire** | $5K (decommissioning, data archive) |

Plus:
- **Phased-rollout dual-running** — old and new resources both running during the transition (typically 2–8 weeks for Replatform, 3–12 months for Refactor)
- **Training** — team needs new skills for the target architecture
- **Tool licenses** — DMS, monitoring add-ons, etc.

**Common omission**: documentation and runbook update labor. Modernizing without updating runbooks creates an operational gap.

---

## Sensitivity factors

| Factor | Effect on modernization TCO |
|---|---|
| **Savings Plan coverage of new compute** | If new compute exceeds existing SP capacity, cost spike until SP refresh |
| **Graviton adoption rate** | Each step toward 100% Graviton drops compute cost ~20% |
| **Spot for non-critical** | Up to 90% off compute on appropriate workloads (batch, dev, fault-tolerant) |
| **Phased-rollout duration** | Doubles compute cost during dual-running phase; longer rollout = higher cumulative cost |
| **Egress changes** | Refactor sometimes increases egress (more inter-service calls); model VPC endpoint plan |
| **Tag coverage of current state** | Bad tagging = imprecise current-state baseline = unreliable comparison |

Always show a 12-month cumulative curve, not just steady-state. The dual-running phase often makes year-1 *more* expensive than baseline before settling lower in year-2.

---

## Output framing

The modernization TCO output should answer:

1. **Current-state monthly run rate** (from CUR — known precisely)
2. **Target-state steady-state monthly run rate** (modeled — has uncertainty band)
3. **One-time modernization cost** (labor + dual-running)
4. **Break-even month** (when cumulative target cost falls below cumulative current cost)
5. **12-month cumulative delta** (the headline number for finance)
6. **Operational savings** (paging hours, patching hours, etc. — separate from cost)

**Don't lead with steady-state savings alone.** A 30% steady-state cost reduction looks great until you see year-1 is +5% due to dual-running and refactor labor. Show the curve.

For Refactor specifically, justify on **business outcomes** (agility, scale, capability), not cost. Cost is a secondary benefit that arrives in year 2+.

---

## Comparison with `aws-migration-assessment`/`tco_modeling.md`

The migration TCO model has fully-loaded on-prem cost components (hardware, power, space, ops headcount) — those don't apply here. If you need the migration TCO framework, hand off to the migration skill. This skill's TCO is purely AWS-vs-AWS.

The migration skill ships a `tco_compare.py` script. There is no equivalent script in the modernization skill — modernization TCO inputs are heterogeneous enough (different per-move) that a generic comparison script overfits. Build a per-engagement spreadsheet via the `xlsx` skill instead.
