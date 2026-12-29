---
name: migration-assessment
description: Assess cross-platform workload migrations and portfolio waves, including AWS and on-premises to Google Cloud. Compare the seven Rs, compatibility, cost, dependency readiness, and human-reviewed target placement; never default to rehost. Use when deciding where and how to migrate an existing workload, not implementing a migration.
---

# Cross-platform migration assessment

Start with an approved inventory export and requirements, not current cloud access. This skill provides assessment and design handoff only; never provision, move data, or change resources. Use synthetic inputs when demonstrating in a public repository.

1. Establish source estate, target, workload scope, owners, data residency, resilience, dependencies, exit timing, evidence and policy. Preview options with the user before selecting.
2. Use the shared offline CLI via `python scripts/run.py --help` (resolve the script path from this skill directory). Read the repository's V2 guide or the packaged copy in `lib/references/v2/guide.md`.
3. Normalize approved JSON/CSV exports; preserve observation dates, stable IDs, provenance and missing fields. Validate inventory. Exit 2 means invalid input; exit 3 means evidence/decision blockers, not success.
4. Enumerate candidates, then request missing evidence. Screen eligibility and every mandatory requirement. Ratings are evidence-backed comparative judgements, not probabilities. Do not score known-ineligible or unknown-gate candidates.
5. Compare monthly cost scenarios on the same demand and service levels. Do not invent discounts, costs, timelines or usage.
6. Present each candidate, trade-offs, evidence, alternatives, and the proposed decision; explicitly justify rehost if selected. Record only externally authorised human review evidence.
7. Plan waves using reviewed decisions, verified dependencies, foundation readiness, capacity, dates and blackout windows. Unresolved cycles or retained dependencies block sequencing. A proposed wave is not authority to execute.
8. Hand approved placements to the appropriate specialist design skill; use `gcp-target-design` for GCP. Use `foundation-assessment` for platform controls and `modernization-assessment` for component improvements.

References: Google Migration Center and Modernization Hub are optional, approved evidence providers. Native tools are not prerequisites. The original AWS skills remain available as legacy entrypoints; do not apply their fallback heuristics to V2.
