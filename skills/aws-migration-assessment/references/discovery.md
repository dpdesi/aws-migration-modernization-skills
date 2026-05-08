# Discovery

Discovery is the **first** phase of any migration of more than ~5 workloads. The recommender, wave planner, and TCO scripts all assume a populated inventory — discovery is what produces it.

This skill **does not perform discovery**. It cannot run AWS Application Migration Service agents, talk to vCenter, query a CMDB, or capture network traffic. What it does is wrap the discovery workflow: pick the right tool, normalize the output, validate completeness, and identify the gaps that interviews need to fill.

## Contents

- [Why discovery matters](#why-discovery-matters)
- [Phase 1: Pick a tool](#phase-1-pick-a-tool)
- [Phase 2: Collect](#phase-2-collect)
- [Phase 3: Normalize](#phase-3-normalize)
- [Phase 4: Validate and gap-detect](#phase-4-validate-and-gap-detect)
- [Phase 5: Stakeholder interviews](#phase-5-stakeholder-interviews)
- [Common pitfalls](#common-pitfalls)

---

## Why discovery matters

Skipping discovery is the most common cause of migrations going sideways at the wave-execution stage. The numbers from real engagements are consistent:

- **15–30% of inventoried workloads have no recent traffic** — Retire candidates that nobody catches early
- **10–20% are duplicated functionality across teams** — Repurchase or consolidate before migrating both
- **Dependencies are misunderstood** in ~40% of self-reported inventories — "this app is standalone" usually means "we don't know what it talks to"
- **Licensing terms change between on-prem and cloud** for ~25% of commercial software — and this surfaces only when someone reads the contract carefully

Two weeks of discovery saves three months of cutover-window crises.

---

## Phase 1: Pick a tool

| Estate type | Recommended primary tool | Why |
|---|---|---|
| VMware-heavy | **AWS Application Discovery Service (ADS) agentless connector** | Reads from vCenter — no agents, no per-VM friction, captures inventory + dependencies |
| Mixed Linux/Windows, no vCenter | **ADS agents per server** | Captures processes, perf data, and TCP connections per host |
| Mature CMDB (ServiceNow, Device42, Tidal) exists | **Export CMDB to CSV → normalize** | Don't duplicate effort; CMDB usually has business owner + criticality fields ADS doesn't |
| Want AWS-generated R recommendations | **AWS Migration Hub Strategy Recommendations** | Consumes ADS data + runs heuristics very similar to this skill's recommender. Use as a second opinion. |
| Cloud-to-cloud (Azure/GCP → AWS) | Source cloud's resource inventory API + manual normalization | No AWS tool reads other clouds directly |
| Mainframe | **AWS Mainframe Modernization assessment tool** + vendor data | Mainframe inventory is its own discipline |

**Default starting point**: ADS agentless via vCenter (lowest friction) + Strategy Recommendations layered on top.

**For data center exit programs**: also engage **AWS Migration Evaluator** (free TCO assessment from AWS). It overlaps with this skill's TCO model but provides an independent cross-check that AWS account managers will accept.

---

## Phase 2: Collect

Discovery has a **runtime cost** that's easy to underestimate.

| Activity | Realistic duration |
|---|---|
| ADS deployment (agentless) | 1–2 days |
| ADS deployment (agents on every server) | 2–6 weeks (rolling deployment + change management) |
| Initial data capture | **Minimum 2 weeks** — to span weekly traffic patterns; 4 weeks is better for monthly batches |
| CMDB export + cleanup | 1–2 weeks |
| Stakeholder data collection (criticality, ownership) | 2–4 weeks (interview lead time) |

A common failure: starting wave planning on the basis of two days of ADS data. Weekly cron jobs and monthly reconciliations are invisible in two days.

---

## Phase 3: Normalize

Whatever the source, the output has to land in this shape (the schema `seven_rs_recommender.py` reads). See [`portfolio_assessment.md`](portfolio_assessment.md) for the full schema.

Source-to-schema mapping for the most common cases:

### From AWS ADS export

ADS exports CSV with columns like `Server.HostName`, `Server.OS.Name`, `Process.Name`, `NetworkConnection.DestinationIp`. Map roughly:

| ADS field | Skill schema field |
|---|---|
| `Server.HostName` | derive `name` and `id` |
| `Server.OS.Name` + `Version` | `os` |
| `Server.NumberOfProcessors`, `Server.TotalRamInBytes` | inputs to AWS sizing in TCO |
| `Process.Name` | hint at `language` / `framework` (java, python, nginx, etc.) |
| `Server.Hypervisor` | `vmware_native` if `vmware`-like |
| Aggregated TCP connections | `dependency_count_inbound` / `dependency_count_outbound` |

ADS does **not** capture: business criticality, change frequency, compliance requirements, license lock-in. Those come from interviews.

### From CMDB export

CMDBs vary, but most have:

| CMDB field (common names) | Skill schema field |
|---|---|
| `application_name`, `app_name` | `name` |
| `business_criticality`, `tier` | `business_criticality` (map "1/2/3/4" or "tier-1/-2/-3" to low/medium/high/critical) |
| `business_owner`, `app_owner` | `owner_team` |
| `monthly_active_users` | `active_users_90d` (×3 with caveat) |
| `last_release_date` → `change_frequency` | derive: <30 days = high, <90 = medium, <365 = low, >365 = none |
| `tech_stack`, `language` | `language` / `framework` |
| `db_type` | `datastore_type` |

### From Migration Hub Strategy Recommendations

Strategy Recommendations exports JSON with per-component R recommendations. Use this as a **cross-check**, not as the source of truth — the recommendations are AI-generated and confidence varies.

---

## Phase 4: Validate and gap-detect

Run `scripts/inventory_validator.py` on the normalized inventory:

```bash
python inventory_validator.py --input inventory.json --pretty
```

The validator returns per-workload completeness scores (0–100) and surfaces:

- Missing required fields (name, deployment_target, datastore_type, business_criticality)
- Workloads with insufficient signal for a confident R recommendation
- Schema-level errors (unknown enum values, type mismatches)

**Use the validator before running the recommender.** A workload with completeness <60 will get a low-confidence R that wastes stakeholder time.

---

## Phase 5: Stakeholder interviews

Interviews fill the gaps the tools can't. The questions to ask depend on the workload archetype — see [`assets/discovery_interview.md`](../assets/discovery_interview.md) for per-archetype question lists.

**Time-box interviews ruthlessly.** A typical pattern:

- 30 min per workload owner — pre-share the questions, capture answers in a shared sheet
- One round of follow-up (one week later) for unanswered questions
- After two rounds, anything still unknown gets flagged "insufficient data" and the workload defaults to a conservative R (usually Rehost or Retain)

Don't let interview gathering become the program's critical path. If a business owner can't be reached in two weeks, the workload's criticality is probably "low" by revealed preference.

---

## Common pitfalls

**1. "We know our apps."** Above ~20 workloads, this is wrong. Discover anyway. If you really do know everything, discovery confirms it cheaply. If you don't, discovery saves you.

**2. Treating ADS data as ground truth for criticality.** ADS captures *technical* signals (CPU, memory, connections). Business criticality is a *business* judgment. Don't infer one from the other.

**3. One-shot interviews.** Discovery is iterative. Stakeholders remember things in round 2 they didn't in round 1.

**4. Inventory in spreadsheets.** Spreadsheets diverge across teams. Keep one authoritative inventory in JSON (or a database), and treat spreadsheets as views, not sources.

**5. Skipping retire candidates.** "We'll figure that out later" → those workloads end up in waves, get migrated, and run forever in AWS at higher cost than on-prem. Decide on retire candidates **before** wave planning.

**6. Letting discovery run forever.** The point of discovery is to start migrating, not to achieve perfect knowledge. Set a discovery deadline (8–12 weeks for an enterprise portfolio), accept the gaps that remain, and start the foundation wave.
