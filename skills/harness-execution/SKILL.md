---
name: harness-execution
description: Execute an approved Odoo issue plan in an isolated worktree with static checks by default.
---

# Execution

Read the approved plan and target repository rules. For a GitHub issue, check its plan
and take it over by [saved-plan.md](../harness-planning/saved-plan.md): a `planned`
label alone is not an approved plan. Take that label off once `up` has made the
worktree. Do not expand scope silently.

Take the mode from the plan. If it has none, or a saved plan says "fast" and not who
asked for it, settle it by the Modes section of
`../elmojtaba-harness/SKILL.md`. If it does not say where the change goes, ask the
[delivery question](delivery.md#the-question) now, then start. If only the permission
to publish is missing, do not stop for it: prepare everything and ask at the end.

Before the first `up` of the session run
[the health check](../elmojtaba-harness/upkeep.md#health-check).

## Regular mode

1. Run `scripts/odoo-agent-up.sh <issue> <slug> --regular --odoo-version <configured-version>`.
   Use the printed worktree, URL and database; never operate on the template or
   the user's development server. Install the worktree's test dependencies.
2. Convert the reproduction or acceptance criteria into a failing test. Implement
   the fix and rerun the same test. For Odoo model/schema changes, upgrade the
   affected module only in this instance before testing.
3. If implementation is delegated, send the plan, failing test, runtime identity
   and project rules. Review the returned diff and run tests yourself. External
   delegation tools are optional and must already be installed/authorized.
4. Fetch, run the static checker against the target branch and fix what it reports
   ([commands](delivery.md#commands)). Then review by `../harness-review/SKILL.md`
   and fix the findings. Doing both before recording keeps the evidence valid.
5. Write the end-user guide by [the user guide step](user-guide.md): start it
   from the template, fill it from the code, render the PDF into the module and
   look at every page.
6. Commit the implementation, spec and guide PDF on the issue branch before
   recording. Run `scripts/odoo-agent-evidence.sh <issue> <spec-path>`, followed by
   `scripts/odoo-agent-evidence.sh <issue> --verify`. A dirty checkout or stale
   evidence must not be reported as passing. Preserve the video and metadata pair.
7. Follow the [delivery steps](delivery.md#steps) for every branch in the plan.
   Publish only if authorized. Include the
   issue, change, validation, tested commit, evidence pair and any limitations.
   After each PR of the issue is opened and pushed, post the guide comment on it,
   and on the GitHub issue when there is one ([user guide step](user-guide.md)).
8. Always run `scripts/odoo-agent-down.sh <issue> --keep-worktree` before handing
   back. Review fixes resume with `up <issue> <slug> --regular`. After a confirmed merge,
   normal `down` can remove the checkout; never add `--force` merely to suppress
   a warning about uncommitted or unpushed work.

## Fast mode

Follow this instead of the regular steps when the task is in fast mode (see
`../elmojtaba-harness/SKILL.md`).

1. Run `scripts/odoo-agent-up.sh <issue> <slug> --fast`. It creates the branch
   and worktree only: no database, filestore or server. Work in that worktree.
2. Implement the change. Do not clone a database, start Odoo, run `-u`, run
   tests in a database or record evidence, and do not use the template or the
   user's development server as a substitute.
3. Check statically what a database would have caught. Run
   `odoo-agent-check.py check --base origin/<target>` ([commands](delivery.md#commands))
   until it exits 0. It covers syntax in Odoo's own Python, undefined names, methods
   defined twice, files missing from the manifest or `__init__`, imports and modules
   that are gone, broken XML, external ids of your own modules, access rules for new
   models, versions, migrations that would never run, and conflicts. Then check by reading what it cannot know: that
   every field, method, group and view of Odoo or another repository that the change
   refers to exists (read the inherited views and models).
   Unit tests may be written, but report them as written and not run.
4. Write the end-user guide by [the user guide step](user-guide.md). `new` keeps
   its "Not tested yet" notice; rendering needs `npm ci` in the worktree, not a
   database.
5. Commit the change and the guide PDF on the issue branch. Review by
   `../harness-review/SKILL.md`, with a reviewer who did not write the change. Then
   follow the [delivery steps](delivery.md#steps) for every branch in the plan. Publish only if authorized; each PR body must
   begin with "Fast mode: not tested in a database" and list what was checked
   statically and what a tester should try first. Then post the guide comment.
6. Run `scripts/odoo-agent-down.sh <issue> --keep-worktree`.

To move to regular, run `up <issue> <slug> --regular` and continue from step 2
of the regular flow.

In both modes, end with [the lessons step](../elmojtaba-harness/lessons.md#at-the-end-of-a-task).
What belongs in the module's screen map goes into the issue branch before its last commit.

When the plan leaves a consequential question unanswered, stop that issue,
explain the gap, clean up its runtime and send the issue back
([the label](../harness-planning/saved-plan.md#the-label)). An explicitly authorized
queue can continue to another planned issue. Report failures, missing reviews and usage limits honestly.
