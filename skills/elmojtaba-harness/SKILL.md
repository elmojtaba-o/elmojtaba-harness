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

Every PR the harness opens carries an end-user guide: a PDF committed with the
module and the same guide as a comment on each PR and on the GitHub issue, if
any. See `../harness-execution/user-guide.md`.

## Modes

Settle the mode before planning and state it in your first reply.

- **Regular** (default): isolated worktree, cloned database and running Odoo.
  Module upgrade, tests in the database, browser spec and verified evidence.
- **Fast**: isolated worktree only. The change is written and checked statically;
  nothing is installed, upgraded, run or recorded in a database.

Use fast only when the user asks for it ("fast", "quick", "no DB test", "skip
testing"). Never choose it yourself to save time, and never fall back to it
because a regular run failed: report the failure instead. A fast change is
**untested**; say so in every report, commit body and PR, and never describe it
as passing or verified. If a fast task turns out to add or alter stored fields,
write a migration, change security rules or touch existing data, say that it
deserves a regular run and let the user decide. `up` without `--fast` on the
same issue promotes it to regular with the work intact.

Only Odoo 17.0 has been integration-tested. Use the configured `--odoo-version`
for new instances. Experimental versions require explicit local configuration;
never infer addon compatibility from a version number.

Respect the user's actual authorization. An instruction to inspect or test does
not authorize pushing, commenting, creating a PR, or merging. A normal execution
request can prepare changes locally; publish only when the user authorizes it.
Never merge on the user's behalf as part of this workflow.
