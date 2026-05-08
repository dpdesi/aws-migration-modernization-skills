# Phased Rollout Patterns (In-Place)

Modernization changes happen in production AWS, often with users on both old and new versions during the transition. These are the patterns for getting from current state to target state without downtime — different from migration cutover (covered in `aws-migration-assessment/cutover_playbooks.md`), which assumes on-prem source and AWS target.

## Contents

- [When to use which pattern](#when-to-use-which-pattern)
- [Lambda alias traffic shifting](#lambda-alias-traffic-shifting)
- [ALB weighted target groups](#alb-weighted-target-groups)
- [Route 53 weighted routing](#route-53-weighted-routing)
- [ECS rolling update vs blue/green](#ecs-rolling-update-vs-bluegreen)
- [RDS engine upgrades](#rds-engine-upgrades)
- [Within-AWS strangler fig](#within-aws-strangler-fig)
- [Rollback design](#rollback-design)

---

## When to use which pattern

| Move | Recommended pattern |
|---|---|
| Lambda runtime upgrade | Lambda alias + weighted shifting |
| Lambda right-size (memory) | In-place update (versioning + alias for safety) |
| EC2 → Fargate | ALB weighted target groups |
| EC2 instance type change | ASG rolling replacement |
| RDS minor version upgrade | In-place during maintenance window (snapshot first) |
| RDS major version upgrade | Read replica promotion or blue/green |
| Replatform self-hosted DB → RDS | DMS + dual-read window |
| Monolith → microservices | Within-AWS strangler fig |
| Container image update | ECS rolling update (small changes) or blue/green (significant changes) |

---

## Lambda alias traffic shifting

Best pattern for Lambda runtime upgrades, function code changes, and right-sizing memory.

```
1. Publish new version (e.g., $LATEST → version 5)
2. Alias `prod` currently points 100% to version 4
3. Shift traffic gradually:
   - Day 1: prod = 95% v4 + 5% v5
   - Day 2: prod = 90% v4 + 10% v5
   - Day 3: prod = 50% v5
   - Day 4: prod = 100% v5
4. CloudWatch alarms on prod alias monitor errors / duration
5. If alarm fires, shift back: prod = 100% v4 in seconds
```

CloudFormation / CDK supports this natively via `AWS::Lambda::Alias` `RoutingConfig.AdditionalVersionWeights`. Use CodeDeploy with the `LambdaCanary10Percent5Minutes` deployment configuration for automated rollout + alarm-based rollback.

**Pitfall**: provisioned concurrency is per-version, not per-alias. Plan PC for both versions during traffic shift.

---

## ALB weighted target groups

Best pattern for EC2 → Fargate migrations, ALB-fronted service changes.

```
1. Create new target group (Fargate-backed) alongside the old (EC2-backed)
2. Update ALB listener rule with weights:
   - old-tg: 100, new-tg: 0  → start
   - old-tg: 90,  new-tg: 10 → shift 10%
   - old-tg: 50,  new-tg: 50 → half
   - old-tg: 0,   new-tg: 100 → cutover
3. Monitor 5xx rate, latency, error budget per target group
4. Tear down old target group + EC2 ASG when stable for 24-48h
```

Use CodeDeploy with `EcsCanary10Percent5Minutes` or similar for automated weight shifts + alarm-driven rollback.

**Pitfall**: sticky sessions (target-group-level) break weighted routing. If you have stickiness, plan to migrate session state to ElastiCache or DynamoDB before this pattern.

---

## Route 53 weighted routing

Use when you need to shift between DNS-resolvable endpoints (different ALBs, regions, or accounts).

```
1. Both endpoints exist (old.example.com, new.example.com)
2. api.example.com is a weighted record set:
   - old endpoint: weight 100, new endpoint: weight 0
3. Shift weights stepwise
4. Health checks on each endpoint with automatic failover
```

Slower than ALB weighted target groups (DNS TTL controls propagation speed). Lower TTL to 60s a day before starting.

**Pitfall**: clients with their own DNS caching (mobile apps, some browsers) may ignore TTL changes. For mobile, plan a longer rollout window.

---

## ECS rolling update vs blue/green

| Pattern | Use when |
|---|---|
| Rolling update (default) | Small change (image tag, env var). Single TG, gradual replacement of tasks within service. |
| Blue/green via CodeDeploy | Significant change (container restructure, port change, health check change). New TG entirely; CodeDeploy swaps. |

**Rolling update**: ECS replaces N tasks at a time (controlled by `minimumHealthyPercent` and `maximumPercent`). Faster, simpler, but no instant rollback — rollback is another rolling update.

**Blue/green**: separate target groups for old and new. CodeDeploy shifts ALB traffic, holds for a soak window, then either commits (deletes old) or rolls back (instant). Use for changes that are hard to undo via another rolling deploy.

---

## RDS engine upgrades

| Upgrade type | Pattern |
|---|---|
| Minor version (e.g., 15.4 → 15.6) | In-place during maintenance window. Snapshot first. Plan ~5–15 min downtime. |
| Major version (e.g., 14.x → 15.x) | RDS Blue/Green Deployments — creates a synced replica on the new version, promotes with <1 min downtime |
| Engine swap (Postgres → Aurora) | DMS replication + dual-write window + cutover; covered in migration cutover playbook |

**RDS Blue/Green Deployments** are the modern AWS-recommended pattern for major version upgrades and parameter-group changes. Cleaner than the older read-replica-promotion pattern.

**Pitfall**: extended support pricing kicks in fast for engine versions past standard support. If you're paying for extended support, every quarter without upgrading costs more.

---

## Within-AWS strangler fig

For monolith → microservices refactor when both old and new run on AWS.

```
1. Router in front of monolith (CloudFront → ALB or API Gateway)
2. New microservice = new path / new feature flag
3. Router rule: matching paths → new service; everything else → monolith
4. Slowly carve out routes
5. When monolith has only residual paths → retire it
```

This is identical to the on-prem-to-cloud strangler fig, just both sides are in AWS. **AWS Migration Hub Refactor Spaces** automates this for AWS-native workloads — it provides the routing layer and lifecycle management for the partial-migration window.

**Pitfall**: the monolith and microservices share a database during transition. Plan for either dual-write or per-context schema separation early.

---

## Rollback design

Every rollout needs a tested rollback. Design rollback **before** rollout, not during.

| Pattern | Rollback mechanism | Time to rollback |
|---|---|---|
| Lambda alias shifting | Move alias weight back | Seconds |
| ALB weighted target groups | Reverse listener weights | Seconds |
| Route 53 weighted | Reverse record weights | Minutes (DNS TTL) |
| ECS rolling update | Trigger another rolling update with previous task definition | Minutes |
| ECS blue/green CodeDeploy | "Stop and rollback" during soak | Seconds |
| RDS minor version | Restore from snapshot | 30+ min (downtime) |
| RDS Blue/Green major | Switch back to blue (kept around for 7 days post-cutover) | <1 min |
| Within-AWS strangler | Revert router rule | Seconds |
| Container image update (ECS) | Roll forward with previous image tag | Minutes |

**Always**: test rollback in a non-prod environment before the prod rollout. A rollback that's never been exercised has unknown reliability.

**Pre-authorize rollback**: the engineer running the rollout should be able to roll back without paging an exec. Define the rollback decision criteria (error rate threshold, latency P99 threshold) and pre-approve them.
