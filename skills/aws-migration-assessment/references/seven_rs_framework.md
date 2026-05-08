# The AWS 7Rs Framework

The 7Rs are the canonical strategies for migrating a workload to AWS. Every workload in a portfolio gets exactly one R. Picking the right R per workload is the assessment skill's primary job.

This file is for reading when you need full definitions, trade-offs, and "when to pick each." For a quick one-liner per R, see the table in `SKILL.md`.

## Contents

- [Retire](#retire)
- [Retain](#retain)
- [Rehost](#rehost)
- [Relocate](#relocate)
- [Repurchase](#repurchase)
- [Replatform](#replatform)
- [Refactor](#refactor)
- [Decision matrix](#decision-matrix)
- [Common mistakes](#common-mistakes)

---

## Retire

**What**: Decommission. The workload doesn't move to AWS — it goes away.

**When to pick**:
- Active users ≈ 0 over a representative window (90 days)
- Functionality is duplicated by another system
- Replaced by an upstream change (e.g., the upstream system now handles this directly)
- Compliance window has passed and data can be archived/deleted

**Watch for**: "Zombie" workloads with no logged users but a quarterly cron job that an executive depends on. Always confirm with a business owner before retiring.

**Cost impact**: 100% cost savings on the workload itself, minus the one-time decommissioning cost (data archive, license termination, hardware disposal).

**Effort**: Low to medium. The technical work is small; the political work (getting sign-off) is often the bottleneck.

---

## Retain

**What**: Keep on-prem. Revisit in a future wave.

**When to pick**:
- Regulatory or data-sovereignty constraint that AWS can't satisfy in the relevant region
- Hard latency requirement to local hardware (factory floor, trading desk)
- Recently refreshed hardware where migration cost outweighs remaining lifecycle value
- Workload depends on a vendor product that explicitly doesn't support cloud
- Mainframe or specialized hardware not yet ready for migration

**Watch for**: "Retain" used as a euphemism for "we don't want to deal with this." Set a re-assessment date (12–24 months out) for every Retain decision so the portfolio doesn't accumulate permanently-deferred workloads.

**Cost impact**: No change.

**Effort**: None now, but the deferred migration cost should be in the portfolio plan.

---

## Rehost

**What**: Lift-and-shift VMs to EC2 with no code changes. AWS Application Migration Service (MGN) is the standard tool.

**When to pick**:
- Time pressure (data center exit deadline, lease expiry)
- Workload is stable and rarely changed
- Re-architecting cost > expected cloud-native benefit
- Need to "get out and optimize later" — explicitly two-phase

**Trade-offs**:
- Fastest migration (weeks per workload)
- Lowest immediate value capture — you're paying cloud prices for VM-shaped workloads
- Optimization comes later or not at all (the "lift, never shift" failure mode)

**Cost impact**: Often net-neutral or slightly higher in year 1 vs on-prem (especially if on-prem is fully depreciated). Savings come from optimization rounds in years 2–3.

**Effort**: Low per workload, high if you have hundreds. MGN automates most of it.

**Hand-off**: `aws-migration-rehost` skill (future). For now, AWS MGN documentation.

---

## Relocate

**What**: Move VMs to VMware Cloud on AWS. The hypervisor stays the same; you're swapping the underlying hardware.

**When to pick**:
- VMware-native operations team that doesn't want to retrain on EC2/EBS
- Need to migrate hundreds of VMs in months, not years
- Want optionality to refactor later without changing infrastructure twice
- vMotion / vSphere features are operationally important

**Trade-offs**:
- Fastest path for VMware shops
- Higher per-VM cost than native EC2
- Limits future use of cloud-native services (you're still in vSphere)
- VMware Cloud on AWS pricing model is different from EC2 — model carefully

**Cost impact**: Typically higher than Rehost-to-EC2, but lower migration cost and faster time-to-value.

**Effort**: Lowest of any "actually move it" R for VMware-heavy estates.

---

## Repurchase

**What**: Drop the existing workload and replace with a SaaS or AWS-native service. "Drop and shop."

**When to pick**:
- A SaaS replacement exists and matches business requirements (CRM → Salesforce, ERP → SAP S/4HANA Cloud, email → Microsoft 365 / Workspaces)
- An AWS-native service replaces a self-hosted equivalent (self-hosted Postgres → Aurora, self-hosted Kafka → MSK, self-hosted ELK → OpenSearch)
- The workload's differentiation is low — you're maintaining undifferentiated heavy lifting

**Trade-offs**:
- Eliminates ongoing maintenance entirely
- Data migration is often the hardest part (export, transform, import, validate)
- Loss of customization compared to self-hosted
- New licensing model, often per-user

**Cost impact**: Can go either way. SaaS is predictable but per-user costs scale with the org. Self-hosted has hidden costs (ops headcount, security patching) that the comparison often misses.

**Effort**: Data migration + integration rework + user training. Don't underestimate change management.

---

## Replatform

**What**: Lift, tinker, shift. Move to AWS with small optimizations during the migration — but no major code changes.

**Common replatform moves**:
- Self-hosted MySQL/PostgreSQL → RDS or Aurora
- Bare-metal app server → ECS Fargate (containerize but don't redesign)
- Self-hosted load balancer → ALB
- File server → FSx or EFS
- Self-hosted Redis/Memcached → ElastiCache
- IIS on Windows Server → App Runner or ECS

**When to pick**:
- Quick wins available without major engineering work
- Operational burden of self-hosting outweighs the migration cost
- A clear managed-service equivalent exists for one or more components

**Trade-offs**:
- Best value-per-effort ratio in most portfolios
- Each component swap has its own gotchas (RDS doesn't support all MySQL plugins; ECS isn't 100% Docker Compose)
- Risk of scope creep into Refactor

**Cost impact**: Usually 10–30% reduction in TCO vs Rehost, plus operational savings.

**Effort**: Medium. Per-component swap work + integration testing + cutover.

**Hand-off**: `aws-containers` for containerization, `aws-cdk` for IaC, `aws-database-migration` (future) for DB swaps.

---

## Refactor

**What**: Re-architect for cloud-native. Significant code change. Often a near-rewrite.

**Common refactor moves**:
- Monolith → microservices (or serverless)
- Synchronous architecture → event-driven
- Self-managed orchestration → Step Functions / EventBridge
- Server-rendered web app → API + SPA + Amplify
- Batch ETL → real-time streaming (Kinesis / MSK)

**When to pick**:
- Existing architecture limits business agility (slow deploys, hard to add features, poor scalability)
- Cloud-native benefits are large and quantifiable (auto-scale to zero, global reach, ML/AI integration)
- Team has the skills (or budget to acquire them)
- Business sponsor accepts a longer timeline

**Trade-offs**:
- Highest cost, longest timeline, highest risk
- Highest ceiling on long-term value
- Requires sustained engineering investment, not a one-time migration project

**Cost impact**: Up-front cost is high. Steady-state cost can be dramatically lower (especially for variable-traffic workloads moving to serverless), but only if the new architecture is actually used.

**Effort**: Large. Treat as a product investment, not an infrastructure project.

**Hand-off**: `aws-serverless` (Lambda/API Gateway/Step Functions/EventBridge), `aws-amplify` (full-stack), `aws-transform` (code-level migrations Java/.NET/Spring), `aws-containers` (containerized refactor).

---

## Decision matrix

Use this as a coarse filter; the recommender script applies a more granular weighted score.

| Factor | Retire | Retain | Rehost | Relocate | Repurchase | Replatform | Refactor |
|---|---|---|---|---|---|---|---|
| Active users = 0 | ✅ | | | | | | |
| Regulatory blocks AWS | | ✅ | | | | | |
| Time pressure (months) | | | ✅ | ✅ | | ⚠️ | ❌ |
| VMware-heavy ops | | | | ✅ | | | |
| SaaS/AWS-native exists | | | | | ✅ | ⚠️ | |
| Managed-service swap available | | | ⚠️ | | | ✅ | |
| Limits business agility | | | ❌ | ❌ | ⚠️ | ⚠️ | ✅ |
| High change frequency | | | ❌ | ❌ | | ⚠️ | ✅ |
| Low business value | ✅ | ⚠️ | ✅ | ✅ | ✅ | | ❌ |

✅ = strong signal for. ⚠️ = possible. ❌ = strong signal against.

---

## Common mistakes

**1. Refactor-everything.** Refactor has the highest ceiling but also the highest cost and risk. In a typical enterprise portfolio, Refactor should be 10–25% of workloads. If your assessment says >30%, re-check whether you're including workloads where the refactor benefit isn't quantified.

**2. Rehost-everything.** The opposite failure mode. Rehost is fast but captures the least value. Pure rehost portfolios end up with a "we lifted, we never shifted" cloud bill that's no cheaper than on-prem.

**3. Repurchase without data migration plan.** SaaS migrations fail on data, not on the SaaS choice. Plan export → transform → import → reconcile before committing.

**4. Retain as a permanent answer.** Every Retain needs a re-assessment date. Otherwise the portfolio accumulates "permanent retain" workloads that block data center exit.

**5. Ignoring people.** The 7Rs are technical strategies, but every R has change-management implications. Repurchase changes daily workflows. Refactor changes team skills. Plan training and org changes alongside the technical migration.

**6. Picking R before discovery.** "We're going to refactor everything" before doing portfolio assessment is anchoring. Discover first, then decide.
