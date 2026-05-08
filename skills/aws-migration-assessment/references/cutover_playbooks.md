# Cutover Playbooks

Generic cutover patterns for switching production traffic from on-prem to AWS. Workload-specific runbooks should reference one of these patterns and add specifics.

## Contents

- [Cutover style selection](#cutover-style-selection)
- [Big bang cutover](#big-bang-cutover)
- [Blue/green cutover](#bluegreen-cutover)
- [Strangler-fig cutover](#strangler-fig-cutover)
- [Database cutover](#database-cutover)
- [Rollback decision tree](#rollback-decision-tree)
- [Cutover-day checklist](#cutover-day-checklist)

---

## Cutover style selection

| Style | Use when | Risk | Reversibility |
|---|---|---|---|
| **Big bang** | Small workload, no statefulness, low-traffic window available | High | Hard — rollback means redoing the cutover |
| **Blue/green** | Stateless or read-mostly workload with fast traffic shift mechanism (DNS, ALB target groups) | Medium | Easy — flip back to blue |
| **Strangler fig** | Long-running migration of a complex/monolithic system | Lowest per step | Per-step rollback; whole-system rollback is expensive |
| **Dual-write** | Stateful workload, can tolerate write fan-out | Medium | Easy during dual-write phase, hard after cutover |

Default to **blue/green** for stateless workloads, **strangler fig + dual-write** for stateful ones.

---

## Big bang cutover

```
T-7 days     Freeze on-prem changes
T-1 day      Final data sync; notify users
T-0          Stop traffic to on-prem; snapshot DB; restore to AWS; route DNS
T+15 min     Smoke tests
T+1 hour     Monitor; abort if SLOs breached
T+24 hours   Decommission on-prem if all green
```

Use only when: total downtime ≤ acceptable window, dataset small enough to copy in the window, no other safer pattern fits.

---

## Blue/green cutover

```
Build green (AWS) in parallel with blue (on-prem)
Sync data continuously (CDC or replication)
Smoke-test green with shadow traffic
Cut over: shift X% of traffic to green via DNS or LB
Increase X stepwise: 1% → 10% → 50% → 100%
Keep blue running for rollback window (24–72 hours)
Decommission blue
```

**Traffic shifting mechanisms**:

- **Route 53 weighted routing** — DNS-based, slow propagation (5+ min), simple
- **Application Load Balancer with weighted target groups** — fast (seconds), requires both stacks behind same LB
- **CloudFront with origin failover** — for static + edge cases
- **Service mesh (App Mesh, Istio)** — fine-grained, complex setup

**Watch for**: DNS TTLs. Lower TTLs to 60s a day before cutover, restore after stable.

---

## Strangler fig cutover

For monolith → distributed migrations. Path-based or feature-based routing slowly peels traffic off the monolith.

```
Phase 1: Router in front (CloudFront / ALB / API Gateway)
         All traffic still goes to monolith.

Phase 2: First slice migrated. Router sends matching paths to AWS.
         Monolith handles everything else.

Phase 3: More slices. Each gets validated independently.

Phase N: Monolith handles only residual paths. Plan retire.
```

**Key controls**:

- **Per-route flag** to flip back to monolith if a slice misbehaves
- **Comparison testing** — send same request to both, compare responses, alert on divergence (don't return both)
- **Feature flags** for finer-grained slices
- **Backward-compatible APIs** so rolling back doesn't break clients

This pattern is detailed in the original monolith→serverless discussion that motivated this skill — the `aws-serverless` skill has the implementation specifics.

---

## Database cutover

Databases are the hardest part. Pick one of:

### CDC (Change Data Capture) with AWS DMS

```
1. Provision target DB on AWS (RDS/Aurora/etc.)
2. DMS task: full load + ongoing replication
3. Wait for replication lag → near zero
4. Application writes → both DBs (dual-write window) OR
   Application reads → AWS, writes → on-prem (delayed cutover)
5. Stop on-prem writes; verify replication caught up; cut writes to AWS
6. Run reconciliation; spot-check rows
7. Decommission DMS task; remove on-prem DB
```

Best when: heterogeneous engines (use DMS + Schema Conversion Tool), or homogeneous with downtime budget.

### Native engine replication

```
MySQL → MySQL: native replication or RDS read replica with promotion
PostgreSQL → PostgreSQL: logical replication
Oracle → Oracle on EC2: Data Guard or GoldenGate
```

Best when: homogeneous engines and you trust native tooling more than DMS.

### Dual-write at the application layer

```
Application writes to old + new DB simultaneously
Reads continue from old DB
After validation window: cut reads to new DB
Stop dual-write
```

Best when: you control the application code and DBs are isomorphic enough that dual-write is cheap.

**Always** include: row count reconciliation, checksum validation on critical tables, replication-lag dashboard.

---

## Rollback decision tree

```
Problem detected during cutover?
├── No → Continue
└── Yes
    │
    ├── Is the problem fixable in <30 min in AWS?
    │   └── Yes → Fix forward (don't roll back)
    │
    ├── Is data still in sync with on-prem?
    │   ├── Yes → Roll back: shift traffic to on-prem
    │   └── No  → Forward-only — fix in AWS or accept downtime
    │
    └── Are users affected?
        ├── Yes (>10% error rate) → Roll back immediately
        └── No (degraded UX) → Investigate, fix forward
```

**Have the rollback decision pre-authorized.** A wave lead should be able to roll back without paging an exec. If exec approval is required mid-cutover, you'll exceed your downtime SLA before approval comes.

---

## Cutover-day checklist

Use this for every cutover. Adapt to the workload.

### T-7 days

- [ ] Freeze non-essential changes on source system
- [ ] Lower DNS TTLs to 60s
- [ ] Confirm rollback procedure tested in staging
- [ ] Notify all stakeholders (users, support, ops, management)

### T-1 day

- [ ] Final data sync; verify replication lag
- [ ] Pre-warm caches and connection pools on AWS side
- [ ] Verify monitoring/alerting on AWS side is firing correctly
- [ ] Confirm rollback authorization with named decision-maker
- [ ] Confirm support coverage during cutover window + 24h after

### T-0

- [ ] Wave lead announces cutover start in incident channel
- [ ] Stop writes to source (if applicable for the pattern)
- [ ] Final replication catch-up verified
- [ ] Shift traffic per pattern (DNS / LB / strangler config)
- [ ] Run smoke test suite — pass = continue, fail = rollback
- [ ] Monitor SLOs for 60 minutes minimum
- [ ] Announce success or rollback decision

### T+24 hours

- [ ] SLOs still green
- [ ] Run reconciliation report (data integrity)
- [ ] Confirm no support tickets above baseline
- [ ] Restore DNS TTLs
- [ ] Schedule decommission of source system

### T+7 days

- [ ] Decommission source (or schedule, depending on rollback window policy)
- [ ] Post-cutover retrospective with the wave team
- [ ] Update runbooks based on lessons learned
