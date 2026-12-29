# AWS Migration & Modernization Skills

> **V2: provider-independent assessment.** The repository now includes an offline toolkit for AWS and on-premises sources targeting Google Cloud, with evidence-gated placement, comparable costs and dependency-aware waves. See the [V2 guide](references/v2/guide.md) for installation, contracts, examples and limitations. The two original AWS skills below remain unchanged. Use the new workflows rather than the legacy defaults for modernisation-first decisions.

New skills: `migration-assessment`, `modernization-assessment`, `foundation-assessment`, `gcp-target-design`.

```bash
python -m cloud_assessment --help
python -m unittest discover -v
python tools/package_skills.py
```


A pack of two [Claude Code skills](https://docs.claude.com/en/docs/claude-code/skills) that own the **assessment phase** for AWS migration and modernization work, then route execution to specialist skills.

| Skill | Use when |
|---|---|
| **`aws-migration-assessment`** | Migrating workloads from on-prem (or another cloud) to AWS. Covers the 7Rs framework, MAP/MRA preparation, portfolio assessment, wave planning, TCO modeling, and cutover playbooks. |
| **`aws-modernization-assessment`** | Improving workloads already running on AWS. Covers 5 modernization moves (right-size, replatform, repurchase, refactor, retire), AWS-side discovery (Compute Optimizer, Well-Architected Tool, Cost Explorer), tech-debt scoring, and in-place phased rollouts. |

Both skills are **methodology orchestrators** — they pick the right strategy and hand off to specialist skills (`aws-serverless`, `aws-containers`, `aws-cdk`, `aws-amplify`, `aws-transform`, `aws-billing-and-cost-management`, etc.) for execution. They don't try to do everything themselves.

---

## Why two skills, not one?

Migration (on-prem → AWS) and modernization (AWS → better AWS) are often discussed together but are different workflows:

- **Different decision frameworks** — 7Rs vs the 5 modernization moves
- **Different discovery tools** — AWS Application Discovery Service / vCenter / CMDB vs AWS Config / Compute Optimizer / Well-Architected Tool
- **Different cost models** — fully-loaded on-prem (hardware + ops + license + space) vs current-AWS-bill (already in CUR)
- **Different cutover patterns** — strangler fig from on-prem vs in-place weighted target groups

Splitting the methodology into two focused skills gives more reliable triggering than one overloaded skill, and a real engagement may invoke both (some workloads migrating, some modernizing).

---

## Pack structure

```
aws-migration-modernization-skills/
├── README.md
├── LICENSE
└── skills/
    ├── aws-migration-assessment/
    │   ├── SKILL.md
    │   ├── references/
    │   │   ├── seven_rs_framework.md         # full R definitions, decision matrix
    │   │   ├── decision_trees.md             # per-archetype: web app / DB / batch / COTS / mainframe
    │   │   ├── discovery.md                  # ADS, CMDB, Migration Hub Strategy Recommendations
    │   │   ├── portfolio_assessment.md       # inventory schema, MAP/MRA
    │   │   ├── wave_planning.md              # foundation/pilot, dependency-driven sequencing
    │   │   ├── tco_modeling.md               # fully-loaded on-prem vs AWS, sensitivity analysis
    │   │   └── cutover_playbooks.md          # big-bang / blue-green / strangler / DB / rollback
    │   ├── assets/
    │   │   └── discovery_interview.md        # per-archetype stakeholder questions
    │   └── scripts/
    │       ├── seven_rs_recommender.py       # workload → recommended R + alternatives + rationale
    │       ├── wave_planner.py               # inventory + deps → ordered waves (json or mermaid)
    │       ├── inventory_validator.py        # schema + completeness scoring + gap detection
    │       └── tco_compare.py                # 3-yr TCO with low/mid/high cases
    └── aws-modernization-assessment/
        ├── SKILL.md
        ├── references/
        │   ├── modernization_framework.md    # the 5 moves, full definitions
        │   ├── decision_trees.md             # per-archetype within AWS
        │   ├── discovery_aws.md              # Config, Compute Optimizer, WA Tool, Cost Explorer
        │   ├── tech_debt_signals.md          # EOL Lambda runtimes, RDS extended support, deprecated services
        │   ├── phased_rollout.md             # alias shifting, weighted target groups, blue/green
        │   └── tco_aws_to_aws.md             # current-AWS vs target-AWS modeling
        └── scripts/
            ├── modernization_recommender.py  # AWS workload → recommended move + rationale
            ├── tech_debt_scorer.py           # components → urgency-ranked tech debt
            └── cost_optimizer_summary.py     # Compute Optimizer recs → ranked by savings
```

---

## Install

Skills are loaded by Claude Code from your `~/.claude/skills/` directory.

### Option 1: clone and symlink (recommended for development)

```bash
git clone https://github.com/dpdesi/aws-migration-modernization-skills.git
cd aws-migration-modernization-skills

# Symlink into your Claude Code skills directory
ln -s "$(pwd)/skills/aws-migration-assessment"      ~/.claude/skills/aws-migration-assessment
ln -s "$(pwd)/skills/aws-modernization-assessment"  ~/.claude/skills/aws-modernization-assessment
```

### Option 2: copy

```bash
git clone https://github.com/dpdesi/aws-migration-modernization-skills.git
cp -r aws-migration-modernization-skills/skills/aws-migration-assessment      ~/.claude/skills/
cp -r aws-migration-modernization-skills/skills/aws-modernization-assessment  ~/.claude/skills/
```

### Option 3: package and install

If you prefer the `.skill` bundle format:

```bash
# Requires the anthropic-skills:skill-creator plugin
python -m scripts.package_skill skills/aws-migration-assessment
python -m scripts.package_skill skills/aws-modernization-assessment
# Then install the resulting .skill files via your Claude Code UI
```

---

## How the skills compose

Both skills follow the same shape:

```
1. Discovery (skill-specific tooling)
2. Per-workload analysis (script-driven)
3. Recommendation (with confidence + alternatives)
4. Phased rollout / wave plan
5. TCO model
6. Hand-off to specialist skill
```

Specialist skills the pack routes to:

| Outcome | Specialist skill |
|---|---|
| Refactor to serverless | `aws-serverless` |
| Refactor to Amplify Gen2 | `aws-amplify` |
| Code-level upgrade (Java/.NET) | `aws-transform` |
| Containerize | `aws-containers` |
| IaC for target state | `aws-cdk` or `aws-cloudformation` |
| Cross-account / IAM | `aws-iam` |
| Cost tracking | `aws-billing-and-cost-management` |
| Diagrams | `drawio` |
| Cost charts / spreadsheets | `xlsx` |

---

## Example prompts that trigger each skill

**Migration:**
- *"We need to migrate our data center to AWS — help me plan the 7Rs assessment"*
- *"Build a wave plan for our 50-workload portfolio migration"*
- *"What's the right strategy for our Oracle EBS workload?"*
- *"Should we lift-and-shift or refactor our legacy Java app?"*

**Modernization:**
- *"Compute Optimizer says my EC2 fleet is over-provisioned — what should we do?"*
- *"Our Lambda functions are on Node 16 — help me plan the upgrade"*
- *"Should we move our self-hosted Postgres on EC2 to RDS?"*
- *"Run a Well-Architected review on our payments service"*

The skills are described "pushy" enough to trigger even when the user doesn't say "migration" or "modernization" explicitly.

---

## Design notes

- **Methodology, not execution** — these skills decide *what* to do, then route to skills that decide *how*.
- **Scripts use stdlib only** — no `pip install` required. Reads JSON from `--input` or stdin, writes JSON to stdout.
- **Honest output** — recommenders surface confidence levels and alternatives, not single-answer verdicts. Margins under 1.5 are flagged "low confidence" so the user knows to dig deeper.
- **Diagrams via mermaid** — `wave_planner.py --format mermaid` emits Gantt + dependency graphs that hand off cleanly to the `drawio` skill via `mcp__drawio__open_drawio_mermaid`. Skills don't render diagrams themselves.
- **Drift caveats on tech-debt data** — Lambda runtime EOL dates and deprecated-service lists shift over time. `tech_debt_signals.md` and `tech_debt_scorer.py` document the staleness risk and tell users to verify against current AWS docs before acting.

---

## Contributing

Issues and PRs welcome. Especially valuable:
- Updates to EOL/deprecation lists in `tech_debt_signals.md` and `tech_debt_scorer.py` as AWS retires services
- New decision-tree archetypes
- Importers for additional discovery tool exports (CMDB-specific normalizers)

---

## License

MIT — see [LICENSE](LICENSE).
