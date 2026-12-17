---
name: harness-execution
description: Execute an approved Odoo issue plan in an isolated worktree with static checks by default.
---

# Execution

Read the approved plan and target repository rules. A `planned` label alone is
not a substitute for an approved plan. Do not expand scope silently.

Default to the Fast mode section below.

## Regular mode on explicit request

1. Run `scripts/odoo-agent-up.sh <issue> <slug> --regular --odoo-version <configured-version>`.
   Use the printed worktree, URL and database; never operate on the template or
   the user's development server. Install the worktree's test dependencies.
2. Convert the reproduction or acceptance criteria into a failing test. Implement
   the fix and rerun the same test. For Odoo model/schema changes, upgrade the
   affected module only in this instance before testing.
3. If implementation is delegated, send the plan, failing test, runtime identity
   and project rules. Review the returned diff and run tests yourself. External
   delegation tools are optional and must already be installed/authorized.
4. Write the end-user guide by [the user guide step](user-guide.md): start it
   from the template, fill it from the code, render the PDF into the module and
   look at every page.
5. Commit the implementation, spec and guide PDF on the issue branch before
   recording. Run `scripts/odoo-agent-evidence.sh <issue> <spec-path>`, followed by
   `scripts/odoo-agent-evidence.sh <issue> --verify`. A dirty checkout or stale
   evidence must not be reported as passing. Preserve the video and metadata pair.
6. Read `../harness-review/SKILL.md`. Publish a PR only if authorized. Include the
   issue, change, validation, tested commit, evidence pair and any limitations.
   After each PR of the issue is opened and pushed, post the guide comment on it,
   and on the GitHub issue when there is one ([user guide step](user-guide.md)).
7. Always run `scripts/odoo-agent-down.sh <issue> --keep-worktree` before handing
   back. Review fixes resume with the same issue/slug. After a confirmed merge,
   normal `down` can remove the checkout; never add `--force` merely to suppress
   a warning about uncommitted or unpushed work.

## Fast mode

Follow this instead of steps 1-7 when the task is in fast mode (see
`../elmojtaba-harness/SKILL.md`).

1. Run `scripts/odoo-agent-up.sh <issue> <slug> --fast`. It creates the branch
   and worktree only: no database, filestore or server. Work in that worktree.
2. Implement the change. Do not clone a database, start Odoo, run `-u`, run
   tests in a database or record evidence, and do not use the template or the
   user's development server as a substitute.
3. Check statically what a database would have caught: `python3 -m py_compile`
   on changed Python, XML well-formedness, every new file listed in the
   manifest and `__init__`, manifest version bumped, every field, method, XML id,
   group and view referenced by the change actually existing (read the inherited
   views and models; grep search domains too), access rules for new models.
   Unit tests may be written, but report them as written and not run.
4. Write the end-user guide by [the user guide step](user-guide.md). `new` keeps
   its "Not tested yet" notice; rendering needs `npm ci` in the worktree, not a
   database.
5. Commit the change and the guide PDF on the issue branch. Read the fast section
   of `../harness-review/SKILL.md`. Publish a PR only if authorized; its body must
   begin with "Fast mode: not tested in a database" and list what was checked
   statically and what a tester should try first. Then post the guide comment.
6. Run `scripts/odoo-agent-down.sh <issue> --keep-worktree`.

For requested database testing, run `up <issue> <slug> --regular` and continue from step 2
of the regular flow.

When the plan leaves a consequential question unanswered, stop that issue,
explain the gap and clean up its runtime. With GitHub write authorization, replace
`planned` with `needs-planning`. An explicitly authorized queue can continue to
another planned issue. Report failures, missing reviews and usage limits honestly.
