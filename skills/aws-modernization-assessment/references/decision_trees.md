# Decision Trees per AWS Workload Archetype

Per-archetype flowcharts for picking the right modernization move. Use to walk through reasoning out loud with the user when the recommender's input attributes are ambiguous.

## Contents

- [EC2 web/API workload](#ec2-webapi-workload)
- [Self-managed database on EC2](#self-managed-database-on-ec2)
- [Already-containerized workload](#already-containerized-workload)
- [Lambda function](#lambda-function)
- [Batch / scheduled job on EC2](#batch--scheduled-job-on-ec2)
- [Stateful data services on EC2](#stateful-data-services-on-ec2)

---

## EC2 web/API workload

```
Compute Optimizer says "over-provisioned by >20%"?
├── Yes
│   └── Right-size first → revisit Replatform/Refactor next quarter
│
└── No
    │
    ├── Stateless?
    │   ├── Yes
    │   │   ├── Spiky traffic + scale-to-zero acceptable? → Refactor → Lambda
    │   │   ├── Steady traffic, container-friendly?      → Replatform → Fargate
    │   │   └── Steady traffic, OS-specific deps?         → Replatform → ECS on EC2 (Graviton)
    │   │
    │   └── Stateful (sticky sessions, local disk)?
    │       └── Replatform: extract state (ElastiCache / DynamoDB / RDS), then containerize
    │
    └── EOL runtime / OS?
        └── Refactor (forced upgrade) → use aws-transform for code-level work
```

**Common tell**: A .NET Framework 4.x app on Windows EC2 → Refactor with `aws-transform` (modernize to .NET 8) is almost always better than Replatform-as-is.

---

## Self-managed database on EC2

The same database often has a different move than the apps that use it.

```
Engine = MySQL/Postgres/Redis/MariaDB?
├── Yes → Replatform → RDS / Aurora / ElastiCache
│   (data migration via DMS or native engine replication)
│
├── Engine = Oracle/SQL Server (commercial)?
│   ├── Cost-driven and willing to migrate → Repurchase to Aurora (with SCT for schema conversion)
│   └── License sunk cost / must keep engine → Replatform to RDS Oracle / RDS SQL Server
│
├── Engine = MongoDB?
│   ├── Standard use → Repurchase to DocumentDB
│   └── Niche features → Repurchase to MongoDB Atlas (SaaS) or stay self-hosted
│
└── Engine = Kafka / Elasticsearch / Cassandra?
    └── Replatform → MSK / OpenSearch / Keyspaces (or Repurchase to vendor SaaS)
```

**Watch for**: Stored procedures, custom UDFs, and DB-engine-specific extensions. These multiply migration effort and sometimes flip the move from Replatform to Refactor.

---

## Already-containerized workload

```
Where is it running?
├── ECS on EC2
│   ├── Per-task CPU usage <30% steady? → Replatform → Fargate (no per-EC2 sizing)
│   └── Specialized hardware (GPU, ARM, large memory)? → keep ECS on EC2, Right-size
│
├── Self-hosted Kubernetes on EC2
│   └── Replatform → EKS (managed control plane) OR
│       Replatform → Fargate (if K8s wasn't really needed)
│
├── Docker Compose on EC2
│   └── Replatform → ECS Fargate (small container count) or App Runner (single service)
│
└── EKS already
    ├── Operating EKS is a burden → Replatform → ECS Fargate (simpler)
    └── EKS suits the team → Right-size only; consider Fargate profiles for low-traffic workloads
```

**Default for new container moves**: Fargate. Only use ECS-on-EC2 or EKS when there's a specific reason (cost at very high scale, K8s skills/tooling investment, specialized hardware).

---

## Lambda function

```
Runtime EOL within 6 months?
├── Yes → URGENT: Refactor (force runtime upgrade) — non-negotiable
└── No
    │
    ├── Cold-start latency causing user-facing issues?
    │   ├── Try SnapStart (Java native; cheap caching for Python/.NET) → first option
    │   ├── Provisioned concurrency → only if SnapStart insufficient
    │   └── ARM/Graviton → 20% faster cold starts often + 20% cheaper runtime
    │
    ├── Memory undersized (Compute Optimizer flags this)?
    │   └── Right-size memory (often counter-intuitively: more memory = lower cost via faster runtime)
    │
    ├── Cost dominated by Lambda invocations + duration?
    │   ├── High invocation rate, short duration → check for SQS batching opportunities
    │   ├── Long duration consistently → consider Refactor to Fargate (>15min) or Step Functions
    │   └── Bursty + idle periods → Lambda is the right pick; Right-size only
    │
    └── Hitting concurrency limits?
        ├── Reserved concurrency on this function (protect downstream)
        └── Or Refactor to Fargate if scale ceiling matters
```

---

## Batch / scheduled job on EC2

```
Runtime <15 minutes?
├── Yes → Refactor → Lambda + EventBridge Scheduler
│
├── Runtime 15 minutes – 4 hours?
│   ├── File-shaped work (read S3, transform, write S3) → Refactor → Step Functions + Lambda map state
│   └── Container-shaped work → Replatform → ECS scheduled task (Fargate)
│
├── Runtime 4 hours – 1 day?
│   └── Replatform → AWS Batch (Fargate or EC2 compute environment)
│
└── Runtime > 1 day OR HPC-ish?
    └── Replatform → AWS Batch with EC2 (Spot for non-urgent), or stay on EC2 with Right-size
```

**Cost watcher**: A nightly batch job on a permanently-running EC2 instance is the most common waste pattern. Replatform to scheduled Fargate or AWS Batch — instance only runs during the job.

---

## Stateful data services on EC2

(Self-hosted Kafka, Elasticsearch, Cassandra, Prometheus, Grafana, Airflow, etc.)

```
Operating cost (paging, patching, scaling) > $50K/year?
├── Yes → Repurchase to managed equivalent
│   • Kafka      → MSK or MSK Serverless or Confluent Cloud
│   • Elastic    → OpenSearch Service or Datadog/Grafana Cloud
│   • Cassandra  → Keyspaces
│   • Prometheus → Amazon Managed Prometheus
│   • Grafana    → Amazon Managed Grafana
│   • Airflow    → MWAA
│
└── No (or no managed equivalent fits)?
    └── Replatform: Right-size + Graviton + Spot for non-critical nodes; stay self-hosted
```

**Cost reality check**: Managed equivalents often have higher list price than self-hosted on EC2. The savings come from eliminated ops effort, faster patching, and avoided downtime — count those in the comparison.

---

## When the workload doesn't fit any archetype

Walk through these in order:

1. **Active users?** If 0 → Retire.
2. **Compute Optimizer recommendations?** If yes → start with Right-size.
3. **Self-managed component with managed equivalent?** → Replatform or Repurchase.
4. **Architecture limiting business agility/scale?** → Refactor.
5. **None of the above?** → Right-size and revisit in 6 months.

The recommender script implements this same fallback.
