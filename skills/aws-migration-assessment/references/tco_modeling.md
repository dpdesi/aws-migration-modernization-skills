# TCO Modeling

How to build a defensible 3-year TCO comparison between current on-prem and target AWS state. The `tco_compare.py` script automates the math; this file explains what to put in.

## Contents

- [Why most TCO comparisons are wrong](#why-most-tco-comparisons-are-wrong)
- [Fully-loaded on-prem cost components](#fully-loaded-on-prem-cost-components)
- [AWS cost components](#aws-cost-components)
- [Migration cost (one-time)](#migration-cost-one-time)
- [Discount mechanisms](#discount-mechanisms)
- [Sensitivity analysis](#sensitivity-analysis)
- [Output framing](#output-framing)

---

## Why most TCO comparisons are wrong

Common failure modes:

1. **On-prem cost is just hardware.** Misses power, cooling, space, ops headcount, software licenses, downtime cost, network gear, data center real estate.
2. **AWS cost is the calculator's first guess.** Misses Savings Plans, Reserved Instances, right-sizing iterations, and Spot for batch.
3. **No migration cost.** Treats day-1 cloud bill as the comparison number, ignoring 6–18 months of migration spend.
4. **No discount curve.** Year 1 is migration-heavy; year 2–3 are when optimization pays off. Showing only year-1 numbers makes AWS look bad.
5. **No sensitivity analysis.** A point estimate hides risk. Show low / mid / high cases.

Always pull both on-prem and AWS numbers from the same costing methodology so the comparison is apples-to-apples.

---

## Fully-loaded on-prem cost components

For each workload (or pooled across workloads), capture annual cost in USD:

| Component | What's in it | Common omissions |
|---|---|---|
| **Server hardware** | Amortized capex, refresh cycles | Refresh cycle (don't compare 5-yr-old hardware to brand-new EC2) |
| **Storage hardware** | SAN/NAS amortized capex | Backup storage, DR replicas |
| **Network gear** | Switches, routers, firewalls amortized | Load balancers, WAN optimizers |
| **Power** | Workload's share of PUE-adjusted draw | Cooling overhead is part of PUE |
| **Space** | Workload's share of rack rent or owned-DC depreciation | Often forgotten for owned data centers |
| **Software licenses** | OS, DB, middleware, monitoring, backup | Per-core licensing changes when you move to cloud |
| **Ops headcount** | FTE × loaded cost × % allocation | Hiring/retention cost is hidden |
| **Network egress** | Internet, MPLS, leased lines | Often pooled across many workloads — allocate fairly |
| **Backup / DR** | Tape, off-site, DR site capacity | Frequently undercounted |
| **Downtime cost** | Revenue/business loss × historical downtime hours | Almost always omitted |

**Rule of thumb**: hardware is typically 20–35% of fully-loaded on-prem cost for an enterprise workload. If your "on-prem cost" is just hardware, you're missing 65–80%.

---

## AWS cost components

For each workload's target architecture:

| Service | What to include |
|---|---|
| **Compute** | EC2 / Fargate / Lambda usage. Apply Savings Plans assumptions where appropriate. |
| **Storage** | EBS, S3 (per tier), EFS, FSx |
| **Database** | RDS / Aurora / DynamoDB. Include reserved-capacity assumptions. |
| **Networking** | NAT Gateway hours + data, Transit Gateway attachments + data, Direct Connect, Inter-AZ transfer |
| **Egress** | Data transfer out — easy to underestimate |
| **Observability** | CloudWatch Logs ingest + storage, CloudWatch Metrics, X-Ray |
| **Security** | GuardDuty, Inspector, Security Hub, KMS, Secrets Manager |
| **Backup / DR** | AWS Backup, S3 cross-region replication |
| **Support** | Business or Enterprise support — often 3–10% of monthly bill |

**Watch for**: NAT Gateway data processing charges. They're frequently the largest "surprise" line item in a migrated workload's bill. Use VPC endpoints for S3, DynamoDB, and other AWS services to avoid this.

---

## Migration cost (one-time)

| Component | Typical scale |
|---|---|
| **Discovery and assessment** | $50–500K depending on portfolio size |
| **Landing zone build** | $100K–1M (one-time, amortize across portfolio) |
| **Per-workload migration labor** | $5K–50K (Rehost) to $100K–1M+ (Refactor) |
| **Tools (MGN, DMS, third-party)** | Usually included with AWS or partner credits |
| **Training** | $5–50K per engineer over the program |
| **Partner / Professional Services** | Often 30–60% of total migration cost for non-trivial programs |
| **Dual-running cost** | Source and target both running during cutover window |

**Dual-running** is the silent killer. Plan for 2–6 months of paying for both on-prem and AWS for the same workload during cutover stabilization.

---

## Discount mechanisms

The script applies these as input toggles:

| Mechanism | Discount range | When applies |
|---|---|---|
| **Savings Plans** (Compute) | 17–66% off compute | 1 or 3 year commit, flexible across EC2/Fargate/Lambda |
| **Reserved Instances** (RDS, ElastiCache) | 30–60% off | 1 or 3 year, less flexible than SP |
| **Spot Instances** | Up to 90% off | Interruptible workloads only — batch, CI, fault-tolerant compute |
| **S3 storage classes** | 40–80% off Standard | Move infrequent data to S3-IA, Glacier IR, Glacier Flexible / Deep Archive |
| **Graviton (ARM)** | 20–40% off compute | When workload runs on Graviton (most modern languages do) |
| **MAP credits** | Variable | If on Migration Acceleration Program |

Don't model 100% Savings Plan coverage — typical mature accounts run 60–85% SP/RI coverage with the rest on-demand.

---

## Sensitivity analysis

Always show three cases:

| Case | Assumptions |
|---|---|
| **Low** | High Savings Plan coverage (80%+), aggressive right-sizing, full ARM adoption, minimal egress |
| **Mid** | Moderate SP coverage (60–70%), realistic right-sizing, partial ARM, average egress |
| **High** | Low SP coverage (30–50%), no right-sizing, no ARM, high egress |

The "low" case is the optimistic floor. The "high" case is what happens if optimization stalls. Stakeholders should see both — claiming only the low case undermines credibility.

---

## Output framing

The TCO output should answer:

1. **Year 1 net cost** (migration + dual-running + AWS run-rate)
2. **Year 2–3 steady-state delta** (AWS run-rate vs on-prem run-rate)
3. **Break-even month** (when cumulative AWS cost equals cumulative on-prem cost)
4. **3-year cumulative delta** (the headline number)
5. **Risk factors** that could change the comparison (egress, SP coverage, dual-running duration)

Don't lead with the 3-year savings number alone. Show the curve. Year 1 is usually break-even or worse; year 2–3 is where the savings show up. Stakeholders who don't understand this expect immediate savings and lose patience by month 6.
