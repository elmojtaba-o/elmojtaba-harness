---
name: harness-review
description: Review harness changes, verify findings and refresh evidence before a human PR handoff.
---

# Review and handoff

Read the diff against the agreed plan and the project's rules. Run
`odoo-agent-check.py check` against each target branch, at the start and again
after every fix; its result belongs in the PR body
(`../harness-execution/delivery.md`). In a regular run, review before recording the
evidence where you can, because every later commit makes it stale. Where independent
reviewers are configured, give them the same brief and read-only access. Missing,
timed-out or quota-limited reviews are incomplete reviews, not agreement.

For each actionable finding, reproduce it before fixing. Preserve the probe and
rerun it after the change. Distinguish confirmed defects, refuted claims and
unresolved decisions. Do not weaken acceptance criteria to make a test pass.

After a review fix, upgrade affected modules in the issue instance, rerun tests,
update the user guide when the fix changes anything it says, commit the updated
code, spec and guide PDF, and re-record/verify the evidence. Check that any
configured CI refers to the current commit. Avoid endless review loops:
a repeated unresolved finding should return to the requester with the evidence.

In fast mode, review the diff against the plan and repeat the static checks
after any fix, updating the guide as above; there is no instance to upgrade and
no evidence to refresh.
Do not request or cite evidence. The handoff states that the change is untested
in a database and names the riskiest untested behaviour.

When GitHub publication is authorized, in the plan or since, prepare the PR for
the reviewer identified by `ODOO_REVIEW_ASSIGNEE`. Include remaining limitations and incomplete review
coverage. Post or update the user guide comment on each PR of the issue, and on
its GitHub issue when there is one (`../harness-execution/user-guide.md`); the
comment's PDF link must point at a pushed commit. Before ending, suspend the
runtime with `down --keep-worktree`.
A passing test or reviewer approval does not authorize an automatic merge.
