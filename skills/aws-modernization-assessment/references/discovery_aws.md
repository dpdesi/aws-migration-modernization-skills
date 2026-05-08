# AWS-Side Discovery

For modernizing workloads already on AWS, discovery uses AWS-native tools — no agents, no vCenter. AWS already knows about your resources; you just need to read what it knows.

## Contents

- [The discovery toolkit](#the-discovery-toolkit)
- [Workflow](#workflow)
- [Per-tool quick reference](#per-tool-quick-reference)
- [Common gotchas](#common-gotchas)

---

## The discovery toolkit

| Tool | What it tells you |
|---|---|
| **AWS Config** | Resource inventory across all accounts/regions: every EC2, RDS, Lambda, S3 bucket, ALB. Configuration history. Drift detection. |
| **AWS Compute Optimizer** | Right-sizing recommendations for EC2, EBS, Auto Scaling groups, Lambda, ECS on Fargate, RDS, idle resource detection |
| **AWS Trusted Advisor** | Idle resources, underutilized resources, security findings, fault tolerance, cost recommendations |
| **AWS Well-Architected Tool** | Workload-by-workload self-assessment against the 6 pillars; outputs an improvement plan |
| **Cost Explorer + CUR** | Cost by service, account, tag, and region. Cost anomaly detection. Savings Plan / RI recommendations. |
| **CloudWatch + Application Signals** | Performance baselines, latency, error rates. Application Signals auto-discovers service maps and dependencies. |
| **AWS Migration Hub Refactor Spaces** | Strangler-fig orchestration when refactoring monoliths into microservices on AWS |
| **AWS X-Ray** | Distributed tracing for performance + dependency mapping |
| **AWS Resource Explorer** | Cross-region resource search |

**Default starting set**: Compute Optimizer + Trusted Advisor + Cost Explorer (with proper tagging) + Well-Architected Tool. Everything else layered on as needed.

---

## Workflow

### Phase 1: Get the inventory

- **AWS Config** in every account, multi-region, aggregated to a central account if you have AWS Organizations
- Tagging policy enforced via Service Control Policies — **every resource needs `CostCenter`, `Owner`, `Environment`, `Workload`, `DataClassification`**
- If tagging is bad, fix tagging before everything else. Untagged resources are invisible to cost analysis and modernization decisions.

### Phase 2: Get the cost picture

- Cost Explorer → cost by tag (`Workload`)
- Cost and Usage Report (CUR) in S3 if you need account-wide queries via Athena (use `aws-billing-and-cost-management`)
- Cost Anomaly Detection enabled on the major services
- Savings Plan utilization report — gives baseline coverage that affects modernization TCO modeling

### Phase 3: Get right-sizing data

- Enable Compute Optimizer (multi-account, organization-wide). It needs ~14 days of CloudWatch metrics to produce confident recommendations.
- Trusted Advisor for idle/underutilized findings (Business Support tier minimum for full data)
- Per-workload: review recommendations, prioritize by `EstimatedMonthlySavings`

### Phase 4: Get architecture signals

- **Well-Architected Tool reviews** per workload — 30 min each, walks through 6 pillars. Output: list of high-risk and medium-risk improvement items.
- **Application Signals** auto-discovers service maps for Lambda, ECS, EKS workloads. No code change needed for Lambda; OTel for ECS/EC2.
- **X-Ray traces** if already enabled — surface latency and dependency hotspots

### Phase 5: Get tech debt signals

- Lambda runtime inventory — flag everything within 6 months of EOL (use `tech_debt_scorer.py`)
- RDS engine version inventory — flag minor versions auto-upgrading and major versions reaching extended support
- Deprecated services in use — `tech_debt_scorer.py` carries a list (App Runner sunset, Cloud9 retirement, etc.)
- Container base images — out-of-date, vulnerable images surface via Inspector

### Phase 6: Decide the move

Feed the discovery output into `modernization_recommender.py`. The recommender expects a workload JSON with both **current state** (what's there) and **observed signals** (Compute Optimizer recommendations, tech debt flags, Well-Architected risks).

---

## Per-tool quick reference

### Compute Optimizer

```
What you set up:
  - Enable in each account (free)
  - Multi-account: opt in via AWS Organizations management account
  - Wait 14+ days for confidence

What you read:
  - Recommendations for EC2, EBS, ASG, Lambda, ECS-Fargate, RDS
  - "Finding" field: under-provisioned / over-provisioned / optimized
  - Estimated monthly savings per recommendation

Modernization use:
  - "Over-provisioned" → Right-size move
  - "Under-provisioned" → tune before deciding move (don't carry under-provisioning into Replatform)
  - "Optimized but old" → check if the recommended type is on Graviton; if yes, that's a free Right-size
```

### Trusted Advisor

```
Free tier covers:
  - Service limits, security groups, IAM password policy, MFA on root, S3 bucket permissions

Business / Enterprise Support adds:
  - Idle EC2 instances, underutilized EBS volumes, idle ELBs, low-utilization RDS, idle DAX, etc.

Modernization use:
  - Idle EC2 / RDS → Retire candidate (confirm with owner first)
  - Underutilized → Right-size or Replatform candidate
  - Cross-reference with Compute Optimizer (TA finds idle, CO sizes the rest)
```

### Well-Architected Tool

```
What it is:
  - Workload-level self-assessment against Reliability, Security, Performance Efficiency,
    Cost Optimization, Operational Excellence, Sustainability

How to use it for modernization:
  - One review per workload before deciding a modernization move
  - Surfaces "high risk issues" — these often map directly to Replatform or Refactor candidates
  - Output: improvement plan with action items, severity, AWS-recommended approach

Time investment: 30-60 min per workload review (with the workload owner present)
```

### Cost Explorer + CUR

```
Cost Explorer:
  - GUI for cost analysis, group by tag/service/account, daily / monthly granularity
  - Savings Plan and Reserved Instance recommendations
  - 12 months of history standard

CUR (Cost and Usage Report):
  - Most granular cost data, S3-delivered
  - Athena queryable via aws-billing-and-cost-management workflow
  - Use when Cost Explorer's filtering isn't enough (e.g., per-Lambda-function cost)

Modernization use:
  - Identify the top 10 most expensive workloads (Pareto: 80% of cost is usually 20% of workloads)
  - Cost trend per workload — flat/growing/declining informs urgency
  - Tag coverage report — untagged cost should be <5%
```

### CloudWatch Application Signals

```
What it does:
  - Auto-discovers service maps for Lambda, ECS, EKS (with ADOT for non-Lambda)
  - SLO tracking per service
  - Latency / error rate / throughput baselines

Modernization use:
  - Service map → workload boundaries for Refactor planning
  - Performance baselines → before/after comparison after a Replatform/Refactor
  - SLO violations → flag workloads where current architecture is failing
```

---

## Common gotchas

**1. Bad tagging makes Cost Explorer useless.** If your `Workload` tag is missing on >20% of resources, fix tagging first. AWS Config rules + SCPs enforce this.

**2. Compute Optimizer needs 14+ days of data.** Spinning up CO and reading recommendations the next day gives "Insufficient data" findings, not real ones.

**3. Trusted Advisor's deep checks need Business Support.** If you're on Developer/Basic, the modernization-relevant checks are missing. Budget the support tier upgrade if running serious assessments.

**4. Well-Architected Tool reviews drift.** A review from 18 months ago doesn't reflect current state. Re-review when the workload changes substantially or every 6–12 months.

**5. Lambda Compute Optimizer only sees invoked functions.** Functions that haven't run in the last 14 days are invisible. They're often Retire candidates anyway, but confirm with the owner.

**6. Multi-account discovery without an org aggregator is brutal.** AWS Organizations + delegated admin for Compute Optimizer, Trusted Advisor, Cost Explorer — set up once, save weeks of cross-account log-in.
