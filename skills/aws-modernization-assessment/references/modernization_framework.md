# The 5 Modernization Moves

For workloads already on AWS, the migration 7Rs don't fit. This framework replaces them with five moves that map to the actual decisions teams make about brownfield AWS workloads.

For a quick one-liner per move, see the table in `SKILL.md`. This file has full definitions, when to pick each, and common mistakes.

## Contents

- [Right-size](#right-size)
- [Replatform](#replatform)
- [Repurchase](#repurchase)
- [Refactor](#refactor)
- [Retire](#retire)
- [Decision matrix](#decision-matrix)
- [Common mistakes](#common-mistakes)

---

## Right-size

**What**: Adjust sizing in place. No code change, no service swap. Same architecture, smaller bill.

**Common right-size moves**:
- EC2 instance class change (m5.2xlarge → m6g.large) — capture both right-size and Graviton in one change
- EBS volume type change (gp2 → gp3, often a free downgrade)
- RDS instance class change with downtime window
- Lambda memory tuning (use AWS Lambda Power Tuning to find the cost-optimal point)
- Auto Scaling group min/max adjustment
- DynamoDB on-demand → provisioned (or vice versa) based on actual traffic shape

**When to pick**:
- Compute Optimizer flags >20% over-provisioned
- Workload's traffic shape is well-understood (no big upcoming change)
- Team doesn't have capacity for a Replatform/Refactor right now
- Quick wins demanded by leadership

**Trade-offs**:
- Lowest effort, lowest ceiling on savings (typically 15–35%)
- Doesn't address operational debt — old service stays old
- Can be undone trivially if it doesn't work

**Hand-off**: `aws-billing-and-cost-management` for the Compute Optimizer workflow + `aws-cdk` for IaC updates to the new sizing.

---

## Replatform

**What**: Swap a component for a managed AWS equivalent. Same code, different runtime/storage/networking layer.

**Common replatform moves**:
- EC2 + manual orchestration → ECS Fargate
- Self-hosted Postgres on EC2 → RDS Postgres or Aurora Postgres
- Self-hosted Redis on EC2 → ElastiCache Redis
- Self-hosted Kafka → MSK (or Repurchase to MSK Serverless)
- Classic Load Balancer → ALB or NLB
- Self-hosted file shares → FSx or EFS
- ASG-managed app → ECS service
- IIS on Windows EC2 → App Runner (where supported) or ECS

**When to pick**:
- Operational burden of the self-managed component is real (paging, patching, scaling tuning)
- Managed equivalent is feature-compatible
- Budget for a multi-week project exists
- Cloud-native maturity is "we run things on AWS but operate them like on-prem"

**Trade-offs**:
- Best value-per-effort ratio for most modernization programs
- Each component swap has its own gotchas (RDS doesn't support all extensions; ECS isn't 100% Docker Compose)
- Risk of scope creep into Refactor

**Cost impact**: Usually 15–40% cost reduction plus large operational savings (fewer pages, faster patches).

**Hand-off**: `aws-containers` for ECS/Fargate, `aws-cdk` for IaC, `aws-database-migration` (future) or AWS DMS docs for DB swaps.

---

## Repurchase

**What**: Drop the self-hosted-on-AWS workload and replace it with a managed AWS service or a SaaS.

**Common repurchase moves on AWS**:
- Self-hosted ELK on EC2 → OpenSearch Service or third-party SaaS (Datadog Logs)
- Self-hosted Jenkins → CodePipeline or GitHub Actions
- Self-hosted CRM/ERP on EC2 → Salesforce / Workday
- Self-hosted Confluence on EC2 → Atlassian Cloud
- Self-hosted Grafana → Amazon Managed Grafana
- Self-hosted Prometheus → Amazon Managed Prometheus
- Self-hosted Airflow → Amazon Managed Workflows for Apache Airflow (MWAA)

**When to pick**:
- Workload's differentiation is low — undifferentiated heavy lifting
- A clear managed equivalent exists with feature parity for your use case
- Ops cost of self-hosting is well-understood and significant
- License/maintenance contract is up for renewal

**Trade-offs**:
- Eliminates ongoing maintenance entirely
- Data migration is the hardest part (export, transform, import, validate)
- Loss of customization compared to self-hosted
- New pricing model — usually per-user or per-event/log-volume, can be expensive at scale

**Watch for**: SaaS tier-up costs as your usage grows. Read the pricing curve, not just the entry tier.

---

## Refactor

**What**: Re-architect the workload itself. Significant code change. Usually a multi-quarter project.

**Common refactor moves on AWS**:
- Monolith → microservices on Fargate, with EventBridge between contexts
- Monolith → serverless (Lambda + API Gateway + Step Functions)
- Server-rendered web app → SPA + API + Amplify
- Synchronous batch ETL → real-time streaming (Kinesis or MSK)
- Self-managed orchestration → Step Functions / EventBridge Pipes
- .NET Framework → .NET 8 (use `aws-transform`)
- Java EE on WebLogic → Spring Boot on Fargate (use `aws-transform`)
- Same-region single-AZ → multi-AZ active-active

**When to pick**:
- Architecture limits business agility (slow deploys, hard to add features, fragile scaling)
- Cloud-native benefits are large and quantifiable (auto-scale-to-zero, global, ML/AI integration)
- Team has the skills (or budget to acquire them)
- Business sponsor accepts a 3–12 month timeline

**Trade-offs**:
- Highest cost, longest timeline, highest risk
- Highest ceiling on long-term value
- Treat as a product investment, not a cost-saving project
- Risk of "migration paralysis" — partial refactor that runs in production for years half-old, half-new

**Cost impact**: Up-front cost is high. Steady-state cost can drop dramatically (especially for variable-traffic workloads going serverless), but only if you actually retire the old architecture.

**Hand-off**: `aws-serverless`, `aws-amplify`, `aws-transform` (code-level), `aws-containers` (containerized refactor).

---

## Retire

**What**: Decommission the AWS workload. It goes away.

**When to pick**:
- Active users ≈ 0 over 90 days
- Functionality is duplicated by another system
- Replaced by an upstream change
- Compliance window has passed

**Watch for**: AWS workloads accumulate "zombie" resources — old EC2 dev environments, S3 buckets from a 2019 project, RDS instances nobody owns. Account-wide AWS Config + tag enforcement surfaces these.

**Cost impact**: 100% savings on the workload itself, minus a small one-time decommissioning cost (data archive, account cleanup).

**Effort**: Low. Tagging discipline and stakeholder sign-off are the bottlenecks, not the technical work.

---

## Decision matrix

| Factor | Right-size | Replatform | Repurchase | Refactor | Retire |
|---|---|---|---|---|---|
| Active users = 0 | | | | | ✅ |
| Compute Optimizer flags over-provisioning | ✅ | ⚠️ | | | |
| Self-managed component with managed equivalent | | ✅ | ⚠️ | ⚠️ | |
| Workload is undifferentiated commodity | | ⚠️ | ✅ | | |
| Architecture limits agility / scale | | ⚠️ | | ✅ | |
| EOL runtime / deprecated service | | ✅ | ⚠️ | ⚠️ | |
| High change frequency + cloud-native fit | | ⚠️ | | ✅ | |
| Time pressure (this quarter) | ✅ | ⚠️ | | ❌ | ⚠️ |
| Limited team capacity | ✅ | ⚠️ | ⚠️ | ❌ | ✅ |

✅ = strong signal for. ⚠️ = possible. ❌ = strong signal against.

---

## Common mistakes

**1. Refactor-everything bias.** Refactor has the highest ceiling but is the most expensive move. Most AWS modernization programs should be 50%+ Right-size and Replatform, with Refactor reserved for genuinely architecture-limited workloads.

**2. Right-size as a one-shot exercise.** Right-sizing should run continuously — Compute Optimizer recommendations update as traffic shape changes. Set up monthly reviews, not annual ones.

**3. Modernizing what's about to be retired.** Always confirm 12-month roadmap before investing. Don't refactor a workload that the business is about to replace.

**4. Skipping Compute Optimizer.** AWS already runs the analysis. Use it as input — don't re-derive Right-size recommendations from scratch.

**5. Refactor without retiring the old version.** A monolith that gets "decomposed" into microservices alongside the still-running monolith costs more than the monolith alone. Plan retirement of the old version into the refactor scope.

**6. Cost-only justification for Refactor.** Refactor rarely pays back on cost alone within a year. Justify on agility / scale / capability, with cost as a secondary benefit.

**7. Ignoring Graviton.** ARM (Graviton) is 20–40% cheaper for compute on most modern language stacks. If you're modernizing compute and not adopting Graviton, the recommender will ask why.
