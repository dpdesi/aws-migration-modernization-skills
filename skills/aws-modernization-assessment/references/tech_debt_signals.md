# Tech Debt Signals

Things to look for in an AWS workload that signal modernization is overdue. The `tech_debt_scorer.py` script consumes this list and rates components by urgency.

## Contents

- [Lambda runtimes](#lambda-runtimes)
- [Database engines](#database-engines)
- [Container base images](#container-base-images)
- [Deprecated AWS services](#deprecated-aws-services)
- [Architectural debt patterns](#architectural-debt-patterns)
- [Graviton non-adoption](#graviton-non-adoption)

The values in this file (EOL dates, deprecation lists) drift over time. **Always verify against current AWS documentation before acting on a recommendation.** This file is a starting point, not a real-time source of truth.

---

## Lambda runtimes

Lambda runtimes have explicit support phases: supported → deprecated (no new functions) → blocked (no updates) → eventually unable to invoke.

Approximate status as of late 2025 — verify before taking action:

| Runtime | Status | Action |
|---|---|---|
| nodejs14.x and earlier | Blocked | Urgent: refactor or migrate function off Lambda |
| nodejs16.x | Deprecated | Plan upgrade to nodejs20.x or 22.x within 6 months |
| nodejs18.x | Approaching deprecation | Plan upgrade to nodejs20.x or 22.x |
| nodejs20.x / 22.x | Supported | Healthy |
| python3.7 / 3.8 | Blocked / Deprecated | Urgent: upgrade to 3.11+ |
| python3.9 | Approaching deprecation | Plan upgrade |
| python3.11 / 3.12 / 3.13 | Supported | Healthy |
| java8.al2 | Approaching deprecation | Upgrade to java17 / java21, evaluate SnapStart |
| java11 / java17 / java21 | Supported | Healthy (java21 with SnapStart for cold starts) |
| dotnet6 | Approaching deprecation | Upgrade to dotnet8 |
| dotnet8 | Supported | Healthy |
| go1.x | Deprecated (use provided.al2023) | Migrate to provided.al2023 |
| ruby2.7 / 3.2 | Mostly retired | Upgrade or move off Ruby Lambda |

**Tech debt scoring**:
- **Blocked**: critical (10/10) — functions can't be updated
- **Deprecated**: high (7/10) — no new functions; existing ones still run but won't get patches
- **Approaching deprecation (within 6 months)**: medium (5/10)
- **Supported**: 0/10

---

## Database engines

| Engine state | Action |
|---|---|
| RDS engine version past **standard support**, in **extended support** | High urgency — extended support is expensive and time-limited |
| RDS engine version 2+ minor versions behind current | Medium — schedule minor version upgrade in next maintenance window |
| Self-managed Postgres / MySQL / etc. on EC2 | Always Replatform candidate; engine version is often badly out of date |
| Oracle / SQL Server with Enterprise Edition licensing | Repurchase to Aurora candidate (license cost reduction) |
| Amazon Aurora MySQL 1 (5.6-compatible) | EOL — Replatform to Aurora MySQL 3 (8.0-compatible) |
| Amazon Aurora MySQL 2 (5.7-compatible) | EOL window approaching — plan upgrade to v3 |
| MongoDB on EC2 | DocumentDB compatibility check + Replatform |

**Tech debt scoring**:
- Engine in extended support (paying premium): 8/10
- 2+ minor versions behind: 4/10
- Self-managed on EC2: 6/10 (modernization target regardless of version)

---

## Container base images

| Signal | Action |
|---|---|
| Base image >12 months old | Replatform: rebuild with current base |
| Inspector finds critical CVEs in image | Critical: patch or rebuild within days |
| Running on x86_64 with no architecture-specific code | Easy Right-size: rebuild for ARM/Graviton, save ~20% |
| Image size >2GB | Refactor opportunity: multi-stage build, distroless |

**Tech debt scoring**:
- Critical CVEs unpatched: 9/10
- Image >12 months old: 5/10
- Not on Graviton when feasible: 3/10 (cost rather than security)

---

## Deprecated AWS services

Services AWS has announced as sunsetting. Always verify against current AWS announcements — this list ages fast.

Approximate state as of late 2025:

| Service | Status | Migration target |
|---|---|---|
| AWS App Runner | Sunset announced | Migrate to ECS Fargate or Lambda |
| AWS Cloud9 | Retired | Migrate to local IDE / VS Code with AWS Toolkit |
| Amazon ML (legacy) | Long retired | SageMaker |
| AWS CodeCommit (new accounts blocked) | Restricted access | Migrate to GitHub / GitLab / Bitbucket |
| AWS CodeStar | Retired | CodePipeline + CodeBuild + CodeDeploy directly |
| Classic Load Balancer | Long deprecated, still works | Replatform to ALB or NLB |
| EC2-Classic | Retired | Migrate to VPC |
| Lambda runtimes (see above) | Various | Upgrade |

**Tech debt scoring**:
- Service announced retiring with hard date <6mo: 9/10
- Service deprecated, still works: 6/10
- Service on long-term sunset path: 3/10

---

## Architectural debt patterns

Things that aren't strictly "deprecated" but are migration-ready:

| Pattern | Action |
|---|---|
| Single-AZ RDS in production | Replatform: Multi-AZ |
| EC2 with manual scripts for orchestration | Replatform: ECS service or Lambda |
| ASG with no scaling policies (always max) | Right-size + add scaling policies |
| Self-managed CI/CD on EC2 (Jenkins on EC2) | Repurchase: CodePipeline / GitHub Actions |
| Self-hosted log/metric pipeline (Logstash, Fluentd on EC2) | Repurchase: CloudWatch Logs / OpenSearch / SaaS |
| Cross-account access via IAM users (not roles) | Replatform: IAM roles + STS |
| Hard-coded credentials in code or env vars | Replatform: Secrets Manager / Parameter Store |
| HTTP-only API Gateway / ELB | Critical: enable TLS |
| Public S3 buckets without explicit need | Critical: review with `securing-s3-buckets` skill |
| No CloudTrail or CloudTrail in only one region | Replatform: multi-region trail |

---

## Graviton non-adoption

Graviton (ARM) is 20–40% cheaper than equivalent x86 instances and often faster for modern language runtimes.

| Workload | Graviton-ready? |
|---|---|
| Modern Node.js, Python, Go, Java | ✅ Yes (recompile/rerun) |
| Modern .NET 6+ | ✅ Yes |
| .NET Framework 4.x | ❌ Not ARM-compatible — Refactor first |
| C/C++ with x86 intrinsics | ⚠️ Audit code |
| Container images x86-only | ⚠️ Need to rebuild for ARM (multi-arch images recommended) |
| Lambda functions | ✅ Yes — change architecture in function config |

**Modernization implication**: Almost every Right-size or Replatform action should default to Graviton unless there's a specific blocker. The recommender flags non-Graviton workloads as a Right-size opportunity.

---

## Using these signals

Feed component versions and service usage into `scripts/tech_debt_scorer.py`. It returns a per-component score and aggregate workload-level urgency. High aggregate scores push the recommender toward Replatform or Refactor (you're going to have to change something anyway — pick the move that captures the most value).
