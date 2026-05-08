# Discovery Interview Templates

Per-archetype question lists for stakeholder interviews. Use these to fill gaps that automated discovery (ADS, CMDB, Migration Hub) can't fill on its own — primarily business judgment fields like criticality, change frequency, and retire candidacy.

## How to use

1. Run `scripts/inventory_validator.py` first. It tells you which fields are missing per workload.
2. Pick the archetype that matches the workload (Web app / Database / Batch / COTS / Mainframe / Internal tool).
3. Pre-share the question list with the business owner 2–3 days before the interview.
4. Time-box the interview to 30 minutes. If you're not done in 30, schedule a follow-up — don't extend.
5. Capture answers directly into the inventory JSON, then re-run the validator.

## General questions (every interview)

Open with these regardless of archetype. They're cheap and surface red flags fast.

| Question | Maps to schema field |
|---|---|
| Who uses this system? Which teams or external customers? | (informs `business_criticality`) |
| Roughly how many active users in the last 3 months? | `active_users_90d` |
| If this system went down for 4 hours during business hours, what's the impact? | `business_criticality` |
| When was the last code change? When was the last deploy to production? | `change_frequency` |
| Are there any compliance constraints — HIPAA, PCI, GDPR, data residency? | `regulatory_constraints` |
| Are there contractual lock-ins on the software stack — vendor licensing tied to specific hardware or hosting? | `license_lock_in` |
| If you were starting this system today, would you build it the same way? Why or why not? | (informs `cloud_native_benefit` and Refactor candidacy) |
| Is there a known SaaS or AWS-native equivalent? | `saas_replacement_available`, `managed_service_match` |
| What's the rough annual cost — hardware, license, ops effort? Even an order-of-magnitude estimate helps. | `annual_onprem_cost_usd` |

---

## Web application (3-tier)

Add these to the general questions:

- What language and framework? Any version constraints? (`language`, `framework`)
- What's the database engine? Self-managed or managed already? (`datastore_type`, `datastore_self_managed`)
- How is it deployed today — VMs, containers, bare metal? (`deployment_target`)
- How many database instances? Replicas? Backup strategy?
- Is there session state? Where? (sticky LB, in-memory, Redis, DB)
- Any background jobs / cron tasks running on the same hosts as the web tier?
- Authentication — internal SSO, external OAuth, custom?
- Average and peak request rate? (sizing input)
- Geographic distribution of users? (region-selection input)

**Red flags to listen for:**
- "We're not really sure what version of $framework we're on" → likely needs Refactor
- "Last release was 3 years ago" → strong Rehost candidate (if used) or Retire (if not)
- "We use a custom load balancer" → Replatform candidate

---

## Database

- Engine, version, edition (Standard / Enterprise)? End-of-support date?
- Self-managed on VMs, or already a managed service?
- Size on disk now, growth rate, projected size in 24 months?
- Read/write split — heavy reads, heavy writes, or balanced?
- Stored procedures, triggers, custom functions? Estimated count and complexity?
- DB-engine-specific features used? (Oracle PL/SQL, SQL Server CLR, Postgres extensions)
- Backup and DR — RPO and RTO targets? Where backups live today?
- Cross-application access — how many distinct apps connect to this DB?
- Any external integrations / replication out (e.g., to a data warehouse)?

**Red flags:**
- Heavy stored procedure usage on Oracle/SQL Server → DMS migration risk multiplier
- ">50 distinct apps connect to it" → cross-cutting workload, plan for multi-wave
- "We rely on Oracle Spatial / Advanced Compression / etc." → engine-specific feature audit before assuming Aurora migration

---

## Batch / scheduled jobs

- How often does it run? Daily, weekly, monthly?
- Typical and worst-case duration?
- What triggers it? Cron, message queue, file drop, manual?
- Inputs and outputs — files (where?), DB tables, API calls?
- Failure mode — does it retry? What happens if it fails silently?
- Who notices when it breaks? Is there alerting?
- Is the schedule itself business-critical, or is "it ran sometime today" enough?
- Is it idempotent? Can it be re-run safely?

**Red flags:**
- "Nobody is sure who set up this cron" → Retire candidate after stakeholder verification
- "It writes to a shared file system that other apps read" → tight coupling, plan migration with consumers
- ">15 minute runtime" → can't be Lambda; needs Fargate, Batch, or Step Functions

---

## COTS / packaged software

- Vendor and product, including version?
- Vendor's official cloud-support stance — supports AWS? VMware Cloud on AWS only? Vendor's own SaaS?
- Licensing model — perpetual, subscription, per-CPU, per-user?
- Customizations — "vanilla" install, configuration only, or custom code modifications?
- Integrations — what other systems read from / write to this product?
- Vendor support contract status and renewal date?
- Internal team that owns the integration — do they have cloud experience?

**Red flags:**
- "We're heavily customized" → migration cost is significantly higher than a fresh deploy
- "Vendor doesn't officially support AWS yet" → Retain or Relocate (VMC), don't lift to EC2 unsupported
- "License is per physical CPU" → cloud licensing terms must be renegotiated before migration

---

## Mainframe / midrange

Mainframe deserves its own playbook — these questions are scoping-level only.

- Platform — z/OS, AS/400 (IBM i), Unisys, other?
- Languages — COBOL, RPG, PL/I, JCL?
- Total LOC and number of programs (rough)?
- Active development or pure maintenance mode?
- Batch vs online — split of workload?
- Integration points — channel-attached devices? IBM MQ? CICS?
- Cost of operating today — MIPS, license, ops headcount?
- Strategic direction — modernize, replace with SaaS, or maintain?

**Red flag:** if the answer to "strategic direction" is unclear or contested, this workload is **Retain** until that's resolved. Don't try to migrate something the business hasn't committed to changing.

---

## Internal tools / shadow IT

(Random Python scripts, Access databases, "John's spreadsheet that runs payroll.")

- Who uses it? Just you, your team, or cross-company?
- What does it do that no sanctioned tool does?
- If it stopped working tomorrow, what would you do?
- Is the source code somewhere we can find it (git, shared drive, "on my laptop")?
- Has it been reviewed for security or compliance?
- Could we replace it with [sanctioned tool / SaaS] in <1 month?

**Default outcome:** Retire after retraining the user on a sanctioned tool. Migration cost almost always exceeds value.

---

## Microservice / API

- Already containerized? In production with what orchestrator?
- Stateless or stateful?
- Average and p99 request latency?
- Steady traffic or spiky? Spike-to-trough ratio?
- Scale-to-zero acceptable, or hot-path requirement?
- Inter-service auth — IAM-based, JWT, mTLS, none?
- Languages — modern (Node, Python, Go) vs legacy (.NET Framework, Java EE)?

**Decision aid:** spiky + stateless + scale-to-zero acceptable → Refactor to Lambda. Steady + stateless → Replatform to Fargate. Stateful → leave it on EC2/ECS until later.

---

## Capturing answers

Drop interview answers directly into the workload's inventory JSON. The validator picks them up immediately:

```json
{
  "id": "app-042",
  "name": "Customer Portal",
  "business_criticality": "high",          // ← from interview
  "active_users_90d": 12500,                 // ← from interview / APM
  "change_frequency": "high",                // ← from interview / git history
  "regulatory_constraints": ["pci"],         // ← from interview
  ...
}
```

Re-run `inventory_validator.py` after each interview round. The completeness score should climb. When it crosses 75 ("high confidence"), the workload is ready for the recommender.
