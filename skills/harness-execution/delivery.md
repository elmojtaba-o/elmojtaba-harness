# Delivery

The user decides once, with the plan, where the change goes and whether you may
publish it.

## The question

Ask it together with the plan, as one question:

> Which branches should this go to, and once the checks pass, may I push, open
> the PRs and post the user guide on them?

Leave out what is already answered. "Do it and open PRs to main and UAT" answers
all of it, and a saved plan with a **Deliver to** line answers the first half.
Offer the repository's long-lived branches: read its instructions, its remote
branches and the bases of its recent PRs. Record the answer in the plan:

- **Deliver to:** `main`, `UAT`
- **Publish:** yes, agreed on 2026-12-24: "yes, both, open them" | ask first

Only an answer about publishing is a yes to publishing. "Do it", "go" or "ok"
starts the work and permits nothing more. In that case record "ask first", do not
ask again now, prepare everything, and ask once at the end, naming the branches.
When no branch is named either, work from `ODOO_BASE_REF`.

## What a yes covers

- Pushing this issue's own branches.
- Opening one PR for each listed branch, with the configured reviewer.
- Posting the user guide on those PRs and on the GitHub issue the work came from.

It does not cover merging, pushing to a long-lived branch, force-pushing,
deploying, a branch that is not listed, a new PR after a merge, or other work found
on the way. Evidence videos can show real data: upload one only when the user or the
repository's rules ask for it.

Stop and ask again when the solution no longer matches the plan, when a check, a
test or a review finding is still open, or when a listed branch needs a different
solution. Say what is wrong first. Moving from fast to regular is not such a case.

## Commands

`odoo-agent-check.py` is in the target repository's `scripts/` when the harness
is installed there. If it is not, use the harness checkout this skill comes from:
resolve this file's real path (the skill folder may be a symlink) and take
`../../scripts/odoo-agent-check.py` from its folder. Run it from the issue
worktree. It reads only; it never changes the repository or a database.

```bash
C=scripts/odoo-agent-check.py      # or the harness checkout's copy
git fetch origin
python3 $C check --base origin/main
python3 $C twin --base origin/UAT --other issue-7-example-fix --other-base origin/main
```

`check` merges the checkout, uncommitted work included, into the base branch in a
temporary place and reports the problems the merge would add:

| Exit | Meaning | What to do |
| --- | --- | --- |
| 0 | No new problem | Read each entry under "Look at these" and any reason it gives for a regular run (Modes in `../elmojtaba-harness/SKILL.md`), then go on. |
| 1 | New problems | Fix them and run it again. If one is wrong, say why in the PR. |
| 2 | It could not run | Not a pass. Fetch the branch, correct its name, or set Odoo's Python. Never create a missing branch; ask. |

It does not know Odoo's own fields, methods and views, and it does not show that
the change works. It names the files it did not check because they belong to no
module.

## Steps

1. **First branch.** Finish the steps of the mode. Just before pushing, fetch and
   run `check --base origin/<first>` once more: someone may have taken your version.
   If that forces a change, commit it, and in a regular run render the guide and
   record the evidence again.
2. **Each further branch** gets its own branch cut from that remote branch, in its
   own worktree and with its own state, never from the first one. Suspend the first
   instance before starting another; both use the same ports.

   ```bash
   scripts/odoo-agent-down.sh 7 --keep-worktree
   export ODOO_BASE_REF=origin/UAT ODOO_AGENT_STATE="$HOME/.odoo-agent-uat"
   export ODOO_WORKTREE_ROOT=<worktrees>/uat
   export ODOO_TEMPLATE_DB=<database built from UAT>
   scripts/odoo-agent-up.sh 7 uat --fast
   ```

   Keep these variables set for every later `up`, `down`, evidence and guide command
   on this branch. Without them the command acts on the first branch's instance. A
   version profile clears `ODOO_TEMPLATE_DB`; there, run `odoo-agent-template.sh set
   <database>` once with this state instead. A fast run only records the name and
   never opens the database, so without a UAT database give a name that says so,
   such as `no_uat_template`.

   Cherry-pick the commits there. Set the version of every changed module above
   the one on that branch, and move the change's migration folder to that version.
   Run `check` with that branch as `--base`, then `twin` against the first branch.
3. **`twin` decides whether this branch needs its own run.** The mode was settled on
   the first branch; do not settle it again.
   - Same change, identical files: no run. The PR says that it carries the change
     tested in the first PR and was not run on this branch.
   - The changes differ, or the files already differed between the branches: explain
     each in the PR body. If the first branch had a regular run, run this one too
     (`up 7 uat --regular`), and check that the printed database is a copy of this
     branch's template. If there is no such template, do not borrow the other
     branch's: leave this PR unpublished and ask.
4. **Push and open the PRs**, each based directly on its target branch: a PR based
   on another PR's branch is closed when that branch is deleted.
5. **Post the guide** on each PR ([user guide step](user-guide.md)). Set the version
   for that branch, and keep the "Not tested yet" notice where the change was not
   tested at all.
6. **Report** one line per branch: the PR link, tested or untested, and what is
   left for the user, such as the order to merge in.

## Later fixes

Before pushing again, check that the PR is still open
(`gh pr view <number> --json state`). Carry each fix to every branch whose PR is
open, then run `check` and `twin` again. If a PR was already merged, its branch is
finished: cut a new one from the updated target branch and ask before opening a
new PR.
