---
name: foundation-assessment
description: Translate cloud foundation capabilities and requirements from AWS or on-premises to Google Cloud. Use for resource hierarchy, project vending, workforce IAM, network segmentation, inspection, governance and auditing; assess readiness independently of workload migration.
---

# Foundation capability assessment

Use source design documents and approved evidence to extract cloud-independent requirements. Map them to candidate Google Cloud patterns, identify policy and implementation differences, record options, owners, acceptance tests and decisions. Do not apply the 7Rs to foundation capabilities.

Use `python scripts/run.py assess-foundation --help` and the V2 guide. The candidate patterns are starting points, never automatic equivalences. A capability is ready only with a documented target pattern, passed tests, evidence and human review. Feed specific readiness IDs into wave planning. Verify whether org-level isolation, Shared VPC/NCC, routing and inspection actually meet required traffic flows. Do not provision resources.
