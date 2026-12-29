---
name: gcp-target-design
description: Draft a Google Cloud target architecture from a reviewed workload placement decision, including compatibility, controls, dependencies, migration tooling, estimated cost assumptions and validation; hand off to approved implementation workflows.
---

# Google Cloud target design

Start from the approved placement decision and its exact input/policy hash, evidence, gate results and target component requirements. Do not convert a proposed or stale decision into an execution handoff.

1. Identify the selected pattern, constraints and supporting evidence. Use the shared CLI to report the assessment; `record-review` records externally supplied human review evidence only.
2. Verify current official Google Cloud documentation, release stage, region, quotas, workload compatibility, service limits and data/identity requirements.
3. Produce a candidate logical architecture, component/service choices and trade-offs, including target cost inputs, deployment prerequisites, control evidence, operational handoff, migration/cutover/rollback tests and unresolved questions.
4. Use Migration Center exports, Modernization Hub, or Application Design Center where authorised and relevant. Third-party Cloud Assist MCP was private preview in December 2026; it is optional and has deployment-capable operations. Do not rely on a prompt as a write barrier.
5. Route implementation to the owner's approved Terraform, runtime and migration tooling. Never provision, migrate data or write to cloud resources through this assessment skill.

Read the provider target catalogue and V2 guide (packaged under `lib/references/v2` for a standalone skill bundle).
