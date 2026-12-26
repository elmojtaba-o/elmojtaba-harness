---
name: elmojtaba-harness
description: Plan and execute GitHub issues in isolated local Odoo environments, check changes statically by default, and prepare pull requests for human review. Use when asked to plan an Odoo task, run a planned issue, work a planned queue, check whether this computer is ready for Odoo work, or clean up old issue databases and checkouts.
---

# Elmojtaba Harness

Read the target repository's own instructions and HARNESS.md first. This skill
coordinates an installed local environment; it does not install Odoo, migrate a
database, publish company data or authorize deployments.

- For interactive requirements and acceptance criteria, read
  `../harness-planning/SKILL.md`.
- For an issue with an approved plan, also one that another session saved on it, read
  `../harness-execution/SKILL.md`.
- To verify and resolve findings before handoff, read
  `../harness-review/SKILL.md`.
- To check this computer, or to clean up what old issues left behind, read
  [upkeep.md](upkeep.md) and nothing else.

Every PR the harness opens carries an end-user guide, unless the agreed plan says no: a
PDF committed with the module and the same guide as a comment on each PR and on the
GitHub issue, if any. See `../harness-execution/user-guide.md`.

Every change passes the static checker before its PR, in both modes. Where it goes
and whether you may publish it is asked once, with the plan. See
`../harness-execution/delivery.md`.

## Scripts and upkeep

Run the scripts that came with this text: resolve the real path of this file (its folder
may be a symlink) and use `../../scripts` from there. Every `scripts/...` in these skills
means that folder. A target repository can carry its own, older copies with the same
names; leave those alone.

- Before the first `up` of a session run `odoo-agent-health.py check`. It says whether
  work can start here and what to fix, and it finds the template for a branch. See
  [upkeep.md](upkeep.md#health-check).
- When the module has a `doc/screen_map.md`, read it before looking for its screens. At
  the end of a task, keep what the next agent needs. See [lessons.md](lessons.md).

## Modes

This section is the only place that decides the mode. Settle it before planning
and state it, with the reason, in your first reply.

- **Fast** (default): isolated worktree only. The change is written and checked statically;
  nothing is installed, upgraded, run or recorded in a database.
- **Regular**: isolated worktree, cloned database and running Odoo.
  Module upgrade, tests in the database, browser spec and verified evidence.
  It is the default for a change that does any of these:
  - adds, removes or alters a stored field (its label or help text does not count);
  - carries a migration or changes existing data;
  - changes who may see or do something: groups, access lines, record rules;
  - creates, posts, reconciles or cancels accounting entries. A report that only
    reads them does not count.

The user's word wins both ways. "Fast", "quick" or "no DB test" keeps any change
fast; "regular" or "test it" makes any change regular. When they choose fast for a
change on the list, do not argue: name the untested risk in the PR and the report.

The plan can miss a reason. `odoo-agent-check.py check` reads them from the change
itself. When it names one and the user did not choose fast, tell them which one and
continue with `up --regular` on the same issue; the work stays intact. Agreeing to a
plan that you marked fast is not choosing fast. Never go the other way: a regular run
that fails is reported as failed, not turned into a fast one. Resume a regular issue
with `up <issue> <slug> --regular`; without the option `up` makes it fast.

A fast change is **untested**; say so in every report, commit body and PR, and never
describe it as passing or verified. It has no evidence to collect.

Only Odoo 17.0 has been integration-tested. Use the configured `--odoo-version`
for new instances. Experimental versions require explicit local configuration;
never infer addon compatibility from a version number.

Respect the user's actual authorization. An instruction to inspect or test does
not authorize pushing, commenting, creating a PR, or merging. A normal execution
request can prepare changes locally; publish only when the user authorizes it.
A yes to publishing in the delivery question is that authorization, for the listed
branches and nothing else. "Do it" is a yes to the work, not to publishing.
Never merge on the user's behalf as part of this workflow.
