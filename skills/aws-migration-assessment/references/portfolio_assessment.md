# Portfolio Assessment

How to discover, inventory, and rationalize a portfolio of workloads before picking R per workload. Required reading when migrating more than ~20 workloads.

## Contents

- [Why bother](#why-bother)
- [Discovery tooling](#discovery-tooling)
- [Inventory schema](#inventory-schema)
- [Rationalization steps](#rationalization-steps)
- [MAP and MRA](#map-and-mra)

---

## Why bother

"We know our apps" is almost always wrong above ~20 workloads. Common surprises in real assessments:

- 15–30% of inventoried workloads have no recent traffic (Retire candidates)
- 10–20% are duplicated functionality across teams (Repurchase or consolidate)
- Dependencies are misunderstood — "this app is standalone" usually means "we don't know what it talks to"
- Licensing terms vary per workload and change between on-prem and cloud
- Hardware refresh cycles don't align with the migration timeline

Discovery surfaces these before they become migration-day problems.

---

## Discovery tooling

| Tool | Use for | Output |
|---|---|---|
| **AWS Application Discovery Service (ADS)** | Agent-based or agentless server inventory, dependency mapping via traffic capture | Server list, processes, network connections, performance metrics |
| **AWS Migration Hub Strategy Recommendations** | AWS-generated R recommendations per workload | Per-workload R recommendation with confidence score |
| **Migration Hub** | Single pane for tracking migration status across tools | Migration progress dashboard |
| **AWS Application Migration Service (MGN)** | Replication agent for Rehost — also captures server config | Replicated server image + metadata |
| **CloudEndure (legacy)** | Predecessor to MGN; only relevant for pre-existing CloudEndure shops | Same as MGN |
| **TSO Logic / Migration Evaluator** | Free TCO assessment tool from AWS | Cost comparison report |
| **Third-party** (Cloudscape, Tidal, Device42, Flexera) | Richer dependency mapping, license tracking | Varies — usually CMDB-style export |

**Default starting point**: Application Discovery Service (agentless via vCenter is least invasive) + Strategy Recommendations.

**For VMware estates**: ADS agentless connector reads vCenter — no agents on every VM. This is the lowest-friction option.

**For Linux/Windows servers without vCenter**: ADS agent on every server. More work, more data.

---

## Inventory schema

The recommender script reads workloads in this shape. Build the inventory in this format from whatever discovery tool you use.

```json
{
  "workload_id": "app-042",
  "name": "Customer Portal",
  "owner_team": "Digital Channels",
  "business_criticality": "high",       // low | medium | high | critical
  "active_users_90d": 12500,
  "change_frequency": "high",            // none | low | medium | high
  "language": "java",                    // language family
  "framework": "spring-boot-2",
  "runtime_version": "java-11",
  "datastore_type": "postgresql",        // mysql | postgresql | oracle | sqlserver | mongodb | dynamodb | none | other
  "datastore_self_managed": true,
  "deployment_target": "vm",             // vm | container | bare-metal | mainframe | saas | serverless
  "os": "linux-rhel-8",
  "regulatory_constraints": [],          // ["hipaa", "pci", "data-residency-eu", "gov-cloud"]
  "saas_replacement_available": false,
  "managed_service_match": "rds-postgres",  // null or AWS service name
  "license_lock_in": false,
  "dependency_count_inbound": 3,
  "dependency_count_outbound": 7,
  "annual_onprem_cost_usd": 142000,
  "time_pressure_months": 18             // months until forced cutover (data center exit, etc.)
}
```

The recommender treats unknown fields as null and weights accordingly.

---

## Rationalization steps

Walk through these in order:

### 1. Inventory completeness

- Every server, VM, container, and SaaS subscription has an entry
- Every entry has a named business owner (not "IT")
- Every entry has at least one observed traffic source (or is flagged as zero-traffic)

### 2. Retire pass

- Filter workloads with `active_users_90d == 0` and `change_frequency == "none"`
- Confirm with business owners (one round of yes/no, time-boxed to two weeks)
- Tag confirmed retirees → no further assessment needed for them

### 3. Retain pass

- Filter workloads with `regulatory_constraints` AWS can't meet, hard latency requirements, or recent hardware refresh
- Set explicit re-assessment date for each (12 / 24 / 36 months)

### 4. Cluster by archetype

- Group remaining workloads by deployment target, language, datastore, and dependencies
- Identical clusters can usually share an R and a wave (e.g., "8 small Spring Boot apps on the same Postgres" → one Replatform pattern)

### 5. Run the recommender per cluster

- Use `scripts/seven_rs_recommender.py` per representative workload
- Apply the result to the cluster, then check outliers individually

### 6. Sanity-check distribution

Healthy enterprise portfolios usually break down roughly as:

| R | Typical % |
|---|---|
| Retire | 5–15% |
| Retain | 5–15% |
| Rehost | 15–35% |
| Relocate | 0–10% (mostly VMware shops) |
| Repurchase | 10–25% |
| Replatform | 15–35% |
| Refactor | 10–25% |

Big deviations from this are signals, not rules. >50% Refactor → over-ambitious. >70% Rehost → under-ambitious. Investigate.

---

## MAP and MRA

**Migration Acceleration Program (MAP)** is AWS's funded migration program. Enterprises with serious migration scope can apply for AWS Professional Services hours, partner credits, and AWS service credits in exchange for committing to a migration plan.

MAP requires a **Migration Readiness Assessment (MRA)** — a structured workshop covering 6 perspectives:

1. **Business** — strategy, KPIs, financial case
2. **People** — skills, org structure, change management
3. **Governance** — risk, compliance, portfolio prioritization
4. **Platform** — landing zone, networking, account structure
5. **Security** — IAM, encryption, threat detection
6. **Operations** — monitoring, incident response, automation

Output: a Migration Readiness Plan (MRP) with capability gaps and a remediation roadmap.

**This skill helps with the Governance and Platform perspectives most directly.** People and Business are out of scope; Security and Operations route to `aws-iam`, `aws-observability`, `aws-billing-and-cost-management`.

If the user mentions MAP/MRA specifically, walk through the 6 perspectives and identify which are in scope for the current conversation, then route appropriately.
