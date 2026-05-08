# Decision Trees per Workload Archetype

Workload-archetype flowcharts for picking the right R when the recommender script's input attributes don't match cleanly. Use these to walk through the reasoning out loud with the user.

## Contents

- [Web application (3-tier)](#web-application-3-tier)
- [Database](#database)
- [Batch / scheduled jobs](#batch--scheduled-jobs)
- [COTS / packaged software](#cots--packaged-software)
- [Mainframe / midrange](#mainframe--midrange)
- [Internal tools / shadow IT](#internal-tools--shadow-it)
- [Microservice / API](#microservice--api)

---

## Web application (3-tier)

```
Has active users?
├── No  → Retire
└── Yes
    │
    ├── Regulatory / latency blocker? → Retain (with re-assessment date)
    │
    ├── SaaS replacement exists & matches reqs? → Repurchase
    │
    ├── High change frequency + cloud-native value high?
    │   └── Refactor (→ aws-serverless or aws-amplify)
    │
    ├── Self-hosted DB / load balancer / caching that has managed equivalent?
    │   └── Replatform (→ aws-containers + RDS/ElastiCache/ALB)
    │
    └── Time pressure or low change frequency?
        └── Rehost (→ AWS MGN to EC2)
```

**Common tell**: A web app deployed less than once a quarter, with no major roadmap changes, is almost always Rehost or Replatform — not Refactor.

---

## Database

The R for a database often differs from the R of the apps that use it. Don't bundle.

```
Self-managed (you run the engine)?
├── Yes
│   │
│   ├── Engine has managed equivalent (MySQL/Postgres/SQL Server/Oracle/Redis/Mongo)?
│   │   └── Replatform → RDS, Aurora, ElastiCache, or DocumentDB
│   │
│   ├── Engine is end-of-life (Oracle EBS, old SQL Server)?
│   │   └── Repurchase (→ Aurora with SCT) or Refactor schema
│   │
│   └── Engine has no good managed match (rare niche DBs)?
│       └── Rehost on EC2 (revisit later)
│
└── Already managed (you outsource it)
    └── Replatform or Repurchase depending on contract
```

**Cross-cutting**: AWS DMS is the migration tool for most engine swaps. AWS Schema Conversion Tool (SCT) handles heterogeneous (e.g., Oracle → Aurora Postgres).

**Watch for**: Stored procedures, custom UDFs, and DB-specific features (Oracle PL/SQL, SQL Server CLR). These are migration risk multipliers.

---

## Batch / scheduled jobs

```
Job runs more than once a quarter?
├── No → Retire (or Retain if compliance-mandated)
└── Yes
    │
    ├── Long-running (>15 min)?
    │   ├── Yes → Refactor → Step Functions / ECS Fargate task / Batch
    │   └── No  → Refactor → Lambda + EventBridge Scheduler
    │
    ├── Mostly file-based (read S3-like, write S3-like)?
    │   └── Replatform → Lambda or AWS Batch (lift the script, change the storage layer)
    │
    └── Tightly coupled to a specific server?
        └── Rehost (and detangle in a later wave)
```

---

## COTS / packaged software

(SAP, Oracle EBS, Microsoft Dynamics, vendor-supplied appliances.)

```
Vendor supports AWS?
├── No → Retain (until vendor catches up, or replace)
│
├── Yes — vendor offers SaaS version?
│   └── Repurchase
│
├── Yes — vendor offers AWS Marketplace AMI / Quick Start?
│   └── Replatform (use the AMI, follow vendor reference architecture)
│
└── Yes — vendor only certifies VM-on-AWS?
    └── Rehost or Relocate (VMware Cloud on AWS)
```

**Always**: Get vendor support sign-off in writing before migrating. License terms often change between on-prem and cloud.

---

## Mainframe / midrange

```
Business-critical and modernization roadmap exists?
├── No  → Retain (strategic decision)
└── Yes
    │
    ├── Replicate via emulation (Micro Focus, Heirloom)?
    │   └── Replatform → AWS Mainframe Modernization (replatform pattern)
    │
    ├── Re-engineer in modern language?
    │   └── Refactor → AWS Mainframe Modernization (refactor pattern) + aws-transform
    │
    └── Lift-and-shift mainframe workload to AWS-hosted equivalent?
        └── Rehost (rare — mainframe-to-EC2 is non-trivial)
```

**Reality check**: Mainframe migrations are multi-year programs. They get their own playbook outside the standard 7Rs flow.

---

## Internal tools / shadow IT

(Random Python scripts, Access databases, "John's spreadsheet that runs payroll.")

```
Who uses it?
├── Nobody in the last 90 days → Retire
│
├── One person → Retire after retraining the user on a sanctioned tool
│
├── A team → Repurchase if a sanctioned tool exists, else Replatform
│
└── Cross-company → Treat as a real workload; back to the main flow
```

**Common pattern**: Shadow IT is where Retire-candidates hide. Often it's safer to retire a tool than to migrate it (less attack surface, lower ops cost).

---

## Microservice / API

```
Already containerized?
├── Yes
│   ├── Stateless + scales to zero is valuable? → Refactor → Lambda / App Runner
│   └── Steady-state traffic? → Replatform → ECS Fargate
│
└── No
    │
    ├── Modern language (Node, Python, Go)?
    │   └── Replatform → containerize → ECS Fargate
    │
    ├── .NET Framework (not .NET Core)?
    │   └── Refactor → modernize to .NET Core/8 (use aws-transform), then Fargate or Lambda
    │
    └── Legacy Java EE on WebLogic/WebSphere?
        └── Refactor → Spring Boot or Quarkus (aws-transform), then Fargate
```

---

## When the workload doesn't fit any archetype

Walk through these questions in order:

1. **Is it used?** No → Retire.
2. **Is it blocked from cloud?** Yes → Retain.
3. **Is there a SaaS or AWS-native equivalent?** Yes → Repurchase.
4. **Are there easy managed-service swaps?** Yes → Replatform.
5. **Is the architecture limiting the business?** Yes → Refactor.
6. **None of the above?** → Rehost (and revisit in a future wave).

The recommender script implements this same fallback.
