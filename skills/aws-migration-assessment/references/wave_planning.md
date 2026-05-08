# Wave Planning

How to sequence migrations across waves when you have many workloads. The wave_planner.py script automates the dependency-aware part; this file explains the principles and the heuristics the script applies.

## Contents

- [What a wave is](#what-a-wave-is)
- [Wave sizing](#wave-sizing)
- [Sequencing principles](#sequencing-principles)
- [Foundation wave](#foundation-wave)
- [Pilot wave](#pilot-wave)
- [Subsequent waves](#subsequent-waves)
- [Common failure modes](#common-failure-modes)

---

## What a wave is

A wave is a batch of workloads migrated together within a defined time window (typically 2–8 weeks). Workloads in the same wave:

- Share migration tooling and team capacity
- Cut over within the wave window
- Have inter-dependencies that justify migrating together (or are independent enough to parallelize)

Waves are not just "batches by team." A wave is a unit of execution and risk.

---

## Wave sizing

Heuristics for wave size:

| Factor | Smaller waves | Larger waves |
|---|---|---|
| Risk tolerance | Low | High |
| Team experience with AWS | Low | High |
| Workload complexity | High | Low |
| Inter-workload coupling | High | Low |
| Cutover automation maturity | Low | High |

Typical first wave: 3–8 workloads. Steady-state waves: 10–25. Final cleanup waves: 1–3 stragglers.

**Don't pack waves tight.** Reserve 30–40% of wave capacity for unknown unknowns. A wave that's "fully booked" has no room to absorb a delayed workload, which then cascades.

---

## Sequencing principles

The wave planner applies these in order:

### 1. Foundation before workloads

You can't migrate workloads until the **foundation wave** is done. Don't skip this — see below.

### 2. Pilot wave first

Always have a pilot wave with 1–3 low-risk, low-criticality workloads. Validate the team's tooling, runbooks, and cutover process on workloads where failure is recoverable.

### 3. Dependency edges drive ordering

If workload A depends on workload B (A calls B), then in most cases B migrates first or in the same wave. The exception: if B is being Replatformed but A can keep talking to the old B over a network bridge during the migration window, you can split them.

The wave planner builds a directed acyclic graph (DAG) of dependencies and topologically sorts.

### 4. Group by R within waves

Within a wave, group workloads sharing the same R. A wave that's all Rehost can use the same MGN runbook. A wave that mixes Rehost and Refactor needs two parallel runbooks and risks overloading the team.

### 5. Spread risk across waves

Don't put all your "scary" workloads in one wave. Distribute high-criticality workloads across waves so a single wave failure doesn't paralyze the migration.

### 6. Respect business calendar

No cutovers during:
- Year-end / quarter-end financial close
- Black Friday / peak season for retail
- Tax season for finance / accounting workloads
- Open enrollment for HR / benefits workloads
- Major product launches

Block these out before sequencing.

### 7. Heuristics the planner uses for ties

When dependencies and R-groups don't fully order workloads, the planner falls back to:

- Lower business_criticality first (build confidence on safer ones)
- Smaller blast radius first (fewer dependent workloads)
- Smaller annual_onprem_cost first (small workloads are usually simpler)
- Higher change_frequency last (busy workloads need more careful timing)

---

## Foundation wave

The foundation wave migrates **enabling capabilities**, not workloads. Skip it at your peril.

| Capability | Skill |
|---|---|
| AWS Organization + multi-account structure | Control Tower / `aws-iam` |
| Landing zone networking (VPCs, Transit Gateway, Direct Connect) | `aws-cdk` / `aws-cloudformation` |
| Identity federation (SSO, SAML, IAM roles for cross-account access) | `aws-iam` |
| Centralized logging (CloudTrail, Config, log archive account) | `setting-up-cloudtrail-multi-region`, `aws-observability` |
| Centralized security (GuardDuty, Security Hub, Inspector) | `aws-iam`, security baseline |
| CI/CD pipeline (CodePipeline, GitHub Actions integration) | `aws-cdk` |
| IaC standards (CDK constructs library, SAM template library) | `aws-cdk`, `aws-cloudformation` |
| Tagging strategy (CostCenter, Owner, Environment, DataClassification) | Documented + enforced via SCPs |
| Cost monitoring (Budgets, Cost Anomaly Detection) | `aws-billing-and-cost-management` |

A typical foundation wave is 6–12 weeks. It's tempting to shortcut — don't. Workloads migrated into a half-baked foundation accumulate technical debt that's expensive to undo.

---

## Pilot wave

Pick workloads matching all of these:

- Low business criticality
- Low user count or internal-only
- Single-team ownership (no political negotiation)
- Representative of common patterns in the portfolio
- Can be rolled back without business impact

The pilot's job is to validate runbooks, not to deliver business value. If the pilot is too easy ("hello world app on Fargate"), it doesn't validate anything. If it's too hard, it blocks momentum. Aim for "boring but real."

After the pilot, do a **post-mortem**. What worked, what didn't, what changes to runbooks. The output of the pilot is updated runbooks, not just a migrated workload.

---

## Subsequent waves

Each wave should have:

- **Wave lead** — single person accountable for the wave's outcome
- **Wave plan** — workload list, R per workload, dependencies, blackout dates, runbook references
- **Cutover schedule** — per-workload time slot during the wave window
- **Rollback plan** — per-workload rollback decision tree
- **Communication plan** — who gets notified at start, midpoint, and end

Cadence: 2–4 weeks per wave is sustainable. Faster than that, the team burns out. Slower than that, momentum dies.

---

## Common failure modes

**1. Skipping the foundation wave.** "We'll do the landing zone in parallel with the first workload migration." This always fails. The first workload exposes every foundation gap, and you fix them under deadline pressure.

**2. Pilot wave too ambitious.** Picking the most strategically important workload as the pilot. This is the second-most-common failure mode. Pilot is for runbook validation, not value capture.

**3. Wave sizing by team capacity, not by complexity.** "We have 8 engineers, so 8 workloads per wave." Workload complexity varies 10x within a portfolio. Size waves by complexity, then assign engineers.

**4. Ignoring dependency edges.** "App A and App B are owned by different teams, so they can be in different waves." If A calls B, the dependency cares more than the team boundary.

**5. Not reserving capacity for the unknown.** Tightly packed waves cascade when one workload slips. Plan to be 60–70% utilized.

**6. Final wave for stragglers becomes a graveyard.** The last 10–15% of a portfolio is the hardest. Plan three "stragglers" waves, not one. Some workloads may end up Retain after deeper analysis, even if originally classed differently.

**7. No retrospective between waves.** Each wave teaches things. If you don't update runbooks between waves, you re-learn the same lessons.
