# Provider-independent assessment (V2)

**V2 is an offline assessment toolkit, not a migration engine.** It can assess AWS and on-premises sources targeting GCP, or AWS destinations using the initial catalogue. Retaining a workload on its source and retiring it are also considered. The original AWS assessment and modernisation skill trees are unchanged; the pre-existing scripts are kept as compatibility entrypoints, not the V2 decision engine. V2 deliberately abstains when evidence is insufficient.

## Install and run

Use Python 3.10+; the CLI and tests use only the standard library. Clone the repository and run `python -m cloud_assessment --help` from its root. The four new skills under `skills/` can be symlinked into the Claude Code user or project skills directory as in the original README, **keeping the complete checkout**. Their `scripts/run.py` locates the shared runtime relative to its resolved path. To copy individual self-contained skills instead, run:

```bash
python tools/package_skills.py
```

It builds four standalone directories (and ordinary zip archives) under `dist/v2-skills/`. Copy or link a complete directory into the desired skills location. The bundle contains the shared engine, policy template, schemas and reference catalogue. It is not an automatic installation into your home or a claim that a hosted .skill installer was tested.

## Assessment workflow

```bash
python -m cloud_assessment normalize --source onprem --format csv --input fixtures/synthetic/onprem_inventory.csv --output /tmp/inventory.json
python -m cloud_assessment validate --input /tmp/inventory.json --policy policies/example.json
python -m cloud_assessment assess --input fixtures/synthetic/portfolio.json --target gcp --policy policies/example.json --output /tmp/decisions.json
python -m cloud_assessment report --input /tmp/decisions.json
python -m cloud_assessment compare-cost --input fixtures/synthetic/cost_scenarios.json
python -m cloud_assessment assess-foundation --input fixtures/synthetic/foundation.json --policy policies/example.json
python -m cloud_assessment plan-waves --input fixtures/synthetic/reviewed_decisions.json --dependencies fixtures/synthetic/dependencies.json --constraints fixtures/synthetic/plan_constraints.json
python -m cloud_assessment modernize --input fixtures/synthetic/modernization.json --policy policies/example.json
```

Exit codes: **0** command completed without reported blockers; **2** malformed/invalid input or CLI error; **3** import, evidence, candidate or wave blockers. A command may return valid JSON and exit 2 or 3; inspect the output. Zero is not execution authorisation, a migration success, or proof of compliance. Diagnostics are on stderr. Report returns Markdown/optional Mermaid without changing decisions. For ordinary inputs, use stdin or `--input`; use `--output` for local results.

The CSV example is intentionally incomplete and the validation/portfolio example intentionally has an unresolved workload; expect exit 3. The good fixtures contain **fictional reviewed observations**, not real approvals, prices or provider measurements. The sample policy's assessment date is fixed for reproducibility; copy and update it explicitly for real assessments.

## Evidence and import contract

`normalize` accepts original workload JSON (legacy field names), already canonical V2 JSON, or a curated CSV with one row per asset. A canonical inventory is a versioned single workload or `{"schema_version":"2.0","workloads":[...]}`. See `schemas/v2/inventory.schema.json` for the wire shape and `fixtures/synthetic/portfolio.json` for a full example. The stdlib validator checks the subset and cross-record rules relevant to the workflow; JSON Schema files are interoperable contracts, not a claim of arbitrary JSON Schema engine support.

Curated CSV columns: `workload_id,name,source_estate_id,environment,owner_id,criticality,asset_id,component_kind,deployment_model,runtime,engine,source_system,observed_at`. Map source-specific headings with `--mapping` JSON of canonical name to actual column name. Source adapters do not infer ownership from a hostname, fabricate usage, or convert an absence of telemetry to zero. Different assets within a logical workload carry their own IDs and estates. Legacy inputs need reconciliation, as they lack explicit requirements and evidence. Preserve dependency details, data classification, costs, utilisation and observation windows from the approved records. Incomplete imports emit issues and need review before candidate selection.

Use the provider's existing approved collector/export rather than deploy another agent:

- **AWS source:** CMDB, AWS Config inventory, CloudWatch/APM telemetry, CUR/approved billing export, Compute Optimizer and Well-Architected findings. Google [Migration Center AWS discovery](https://docs.cloud.google.com/migration-center/docs/discover-aws-assets) can supply supported inventory; its AWS TCO output is EC2/RDS-only. Reconcile omitted services separately.
- **On-premises source:** CMDB/vCenter and approved guest-state/utilisation/APM exports, licence/vendor contracts and finance inputs. [Migration Center inventory discovery](https://docs.cloud.google.com/migration-center/docs/run-inventory-discovery) supports VMware, and guest discovery/IP scan can be used for supported on-premises devices. Verify data sharing, collection scope and performance windows first.
- **GCP source:** Cloud Asset Inventory, Cloud Monitoring, billing and [Recommender](https://docs.cloud.google.com/recommender/docs/recommenders) exports. Initial V2 normalisation is a curated-file contract, not a direct parser for every raw vendor export or SDK collector.

To add reviewed optimisation observations run `normalize-signals --source aws|gcp|onprem --inventory inventory.json --input findings.json`. The JSON contains a `recommendations` or `findings` array, each with workload ID, resource ID, finding/action, source reference, observation timestamp, rationale and optional performance/compatibility review, source estimated monthly savings. AWS's existing simplified `estimated_monthly_savings_usd` is supported. Duplicate resource/action alternatives are reported, not summed; undersizing is not a savings claim. Use `modernize` for evidence-backed component opportunities (rightsizing, replatform, repurchase, refactor, retire, lifecycle-upgrade), not migration. Component lifecycle fields require a current official source reference, observation and status; unsupported or unknown is not deemed compliant. Legacy AWS-specific scorer remains unchanged.

## Decision contract

Assess against explicit policy and a versioned catalogue. Initial candidate patterns are in `references/v2/target_catalog.json`. Current components and target candidates are separate. The original seven Rs remain: retire, retain, rehost, relocate, repurchase, replatform, refactor; modernisation actions can accompany a strategy. GCP VMware Engine is an optional candidate, not a mandated relocation. The V2 catalogue covers AWS/GCP as destinations; private-cloud destinations require a later explicit catalogue.

For each candidate evaluation, populate `candidate_evaluations[candidate_id].gates[gate_id]` with status `pass|fail|unknown`, rationale and evidence_refs. Common and strategy-specific minimum gates cannot be removed in custom policies. Each mandatory requirement also produces a gate `requirement:<id>`. If something does not apply, record evidence-backed rationale for that gate rather than omitting it. Applicability is a coarse source-component filter, never proof of compatibility. A failed gate excludes the candidate; an unknown mandatory gate blocks ranking. The reference catalogue lists candidates rather than confirming current feature coverage.

Each moving candidate also needs a complete `target_components` mapping, with `source_component_id`, `target` and `evidence_refs` for every source component. Unmapped components block a recommendation. Each eligible candidate needs every weighted metric (values 0–5, higher is better) with rationale and evidence_refs. Policy weights are illustrative until approved; adjust them explicitly. Unknown relevant alternatives or measurements return needs_evidence rather than defaulting to rehost. All failed options return no_eligible_candidate. Tied eligible scores return needs_review; a leading eligible candidate is not the decision. Rehost explicitly requires alternatives compared. Retire requires owner support, usage/dependency evidence and retention review. The CLI verifies evidence references/timestamps and review-record shape, not semantic truth or the reviewer's identity; approved organisational access/workflow must verify claims.

`record-review` records an externally obtained human decision; provide workload_id, candidate_id, exact input_hash from the output, reviewer_id, reviewed_at, evidence_ref and rationale. Decisions are not executable. On reassessment, `--prior old-decisions.json` checks the input/policy/catalogue hash, current decision status and reviewer metadata before carrying forward approval. Inconsistent or outdated approvals cannot override evidence gates. The approved handoff contains target pattern, component design supplied in candidate evaluation and reference; design and approval are still required before implementation. No cloud writes.

## Cost and wave contracts

`compare-cost` requires explicit horizon, currency, cash/allocated/fully-loaded basis, common comparison basis, baseline categories for each month and candidate/scenario schedules. Every month supplies source_remaining, target_running, transition and exit_costs category maps; zero is explicit. Source costs that cannot be avoided remain in the schedule. Exclude unconfirmed discounts; enter verified rate assumptions and any remaining commitments. `steady_state_from_month` identifies the first representative running-cost month if there is one; no steady-state assertion is made if omitted. Each supplied monthly cost category is rounded to currency cents before aggregation. The model keeps observed and forecast separate in the supplied assumptions. It returns decimal strings and a cumulative cost curve; `first_cumulative_saving_month` is the first positive cumulative delta, and `break_even_month_after_deficit` is recovery of a prior deficit. This is not vendor pricing, a VAT calculation or a claim of actual cash savings.

`plan-waves` requires reviewed, eligible placement decisions (proposed is allowed only when `allow_provisional:true`), an inventory-level dependency export and supplied constraints. The external dependency object uses `consumer_workload_id`, `provider_workload_id`, `cutover_constraint` (hard, coexistent, unknown); coexistent requires validation flag and evidence. Known dependency edges retained in decisions are reconciled with the supplied graph. Dependencies on retained workloads remain explicit; retirees cannot serve as a prerequisite. Provide foundation readiness (or `--foundation` output), optional `workload_metadata` per workload (team, tool, effort_units, duration_days), capacity limits, blackout date intervals, explicit start date, and optional approved atomic move groups. A cycle without an explicit validated atomic group or verified coexistence is blocked. Weeks are not inferred from R-strategy. Undated plans are orders, not calendar commitments; deadlines are only verified for dated waves. Ready groups with earlier deadlines (including prerequisites of deadline-bound workloads) receive priority, and incompatible wave durations are separated. This greedy ordering is not a global feasibility proof; missed deadlines under the proposed order require alternative schedule review. A pilot candidate is a proposal for review, not a guaranteed low-risk pilot. The CLI does not perform an actual migration, traffic shift or rollback.

## Native tool and target-design references

- [Google Cloud migration and modernisation overview](https://docs.cloud.google.com/docs/migration/overview/migrate-modernize-overview)
- [Workload assessment and discovery](https://docs.cloud.google.com/architecture/migration-to-gcp-assessing-and-discovering-your-workloads)
- [Migration Center planning](https://docs.cloud.google.com/migration-center/docs/migration-planning-overview)
- [Modernization Hub](https://docs.cloud.google.com/modernize/hub/overview): supported legacy assessments include Java and .NET. [Code assessments](https://docs.cloud.google.com/modernize/hub/app-modernization-assessment) may send code to Gemini and incur underlying resource charges. Internal approval is required before using proprietary materials.
- [Application Design Center / Cloud Assist](https://docs.cloud.google.com/cloud-assist/design-application) and [third-party MCP](https://docs.cloud.google.com/cloud-assist/configure-mcp): third-party MCP was private preview on 29 December 2026, and includes deployment-capable tooling. Optional only; least-privilege access and data approval, not prompts, are the write boundary.
- [GCP foundations blueprint](https://docs.cloud.google.com/architecture/blueprints/security-foundations), [landing zone network design](https://docs.cloud.google.com/architecture/landing-zones/decide-network-design) and [NCC release notes](https://docs.cloud.google.com/network-connectivity/docs/network-connectivity-center/release-notes). Validate control intent and acceptance tests; cross-project hybrid spokes were preview in December 2026.
- [Cost optimisation pillar](https://docs.cloud.google.com/architecture/framework/cost-optimization)
- [Migration validation best practices](https://docs.cloud.google.com/architecture/migration-to-google-cloud-best-practices)

## Validation and next increments

Offline assessment, structured inputs, gates, comparable costs and dependency planning are implemented. Live inventory and billing APIs, commercial entitlement checks, provider SKU price ingestion, a private-cloud destination catalogue, automatic Terraform/Draw.io generation, live migration execution, and enterprise approval-system integration are **not** implemented. The GCP design skill drafts and routes an informational handoff from reviewed evidence. Before use on actual enterprise workloads, validate the exact supported service configuration with the relevant provider and security/architecture owners. No proprietary data or credentials belong in this public repository.

Run `python -m unittest discover -v` from the repository root. The golden compatibility suite captures original seven-script outputs against baseline commit 2268d5940f650476d51b7ecb77b04da73b3a2ac4. Known old defaults remain in legacy entrypoints for compatibility; use V2 for modernisation-first assessment. New tests exercise incomplete evidence, blocked and compared candidates, cost schedules, wave dependencies, readiness, CLI and packaged skill entrypoints.
