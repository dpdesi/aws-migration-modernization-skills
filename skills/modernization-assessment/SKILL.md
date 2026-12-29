---
name: modernization-assessment
description: Assess improvements to existing AWS, Google Cloud or on-premises workloads, including rightsizing, managed services, lifecycle upgrades, refactor, replace and retire. Use for evidence-backed optimisation and technical debt without automatically moving resources.
---

# Workload modernisation assessment

Collect approved source utilisation, costs, lifecycle and compatibility evidence. Use `python scripts/run.py normalize-signals --help` then `modernize --help`. Consult the V2 guide for contracts. Normalise the provider's observations into an inventory, retaining source reference and timestamp. Review duplicates, underprovisioning, missing and stale evidence. Do not sum overlapping savings.

Use the shared CLI's `modernize` command, with an explicit policy and evidence-backed findings. Confirm proposed changes against capability, performance, compatibility, operating model and costs. Do not assume idle workloads can retire; batch, retention, dependency and business-owner evidence matters. If no reliable observation is available, request evidence or defer rather than defaulting to rightsizing. The output is a review proposal, not authority to change production. Use the migration assessment for cross-platform placement.
