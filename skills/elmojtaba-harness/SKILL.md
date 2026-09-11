---
name: elmojtaba-harness
description: Plan and execute GitHub issues in isolated local Odoo environments, verify changes with browser evidence, and prepare pull requests for human review. Use when asked to plan an Odoo task, run a planned issue, or work a planned queue with this harness.
---

# Elmojtaba Harness

Read the target repository's own instructions and HARNESS.md first. This skill
coordinates an installed local environment; it does not install Odoo, migrate a
database, publish company data or authorize deployments.

- For interactive requirements and acceptance criteria, read
  `../harness-planning/SKILL.md`.
- For an issue with an approved plan, read `../harness-execution/SKILL.md`.
- To verify and resolve findings before handoff, read
  `../harness-review/SKILL.md`.

Only Odoo 17.0 has been integration-tested. Use the configured `--odoo-version`
for new instances. Experimental versions require explicit local configuration;
never infer addon compatibility from a version number.

Respect the user's actual authorization. An instruction to inspect or test does
not authorize pushing, commenting, creating a PR, or merging. A normal execution
request can prepare changes locally; publish only when the user authorizes it.
Never merge on the user's behalf as part of this workflow.
