---
name: harness-execution
description: Execute an approved Odoo issue plan with a separate Git worktree, database and local runtime, then produce verifiable evidence for review.
---

# Execution

Read the approved plan and target repository rules. A `planned` label alone is
not a substitute for an approved plan. Do not expand scope silently.

1. Run `scripts/odoo-agent-up.sh <issue> <slug> --odoo-version <configured-version>`.
   Use the printed worktree, URL and database; never operate on the template or
   the user's development server. Install the worktree's test dependencies.
2. Convert the reproduction or acceptance criteria into a failing test. Implement
   the fix and rerun the same test. For Odoo model/schema changes, upgrade the
   affected module only in this instance before testing.
3. If implementation is delegated, send the plan, failing test, runtime identity
   and project rules. Review the returned diff and run tests yourself. External
   delegation tools are optional and must already be installed/authorized.
4. Commit the implementation and spec on the issue branch before recording.
   Run `scripts/odoo-agent-evidence.sh <issue> <spec-path>`, followed by
   `scripts/odoo-agent-evidence.sh <issue> --verify`. A dirty checkout or stale
   evidence must not be reported as passing. Preserve the video and metadata pair.
5. Read `../harness-review/SKILL.md`. Publish a PR only if authorized. Include the
   issue, change, validation, tested commit, evidence pair and any limitations.
6. Always run `scripts/odoo-agent-down.sh <issue> --keep-worktree` before handing
   back. Review fixes resume with the same issue/slug. After a confirmed merge,
   normal `down` can remove the checkout; never add `--force` merely to suppress
   a warning about uncommitted or unpushed work.

When the plan leaves a consequential question unanswered, stop that issue,
explain the gap and clean up its runtime. With GitHub write authorization, replace
`planned` with `needs-planning`. An explicitly authorized queue can continue to
another planned issue. Report failures, missing reviews and usage limits honestly.
