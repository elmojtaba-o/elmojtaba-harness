---
name: harness-review
description: Review harness changes, verify findings and refresh evidence before a human PR handoff.
---

# Review and handoff

Read the diff against the agreed plan and the project's rules. Where independent
reviewers are configured, give them the same brief and read-only access. Missing,
timed-out or quota-limited reviews are incomplete reviews, not agreement.

For each actionable finding, reproduce it before fixing. Preserve the probe and
rerun it after the change. Distinguish confirmed defects, refuted claims and
unresolved decisions. Do not weaken acceptance criteria to make a test pass.

After a review fix, upgrade affected modules in the issue instance, rerun tests,
commit the updated code and spec, and re-record/verify the evidence. Check that
any configured CI refers to the current commit. Avoid endless review loops:
a repeated unresolved finding should return to the requester with the evidence.

In fast mode, review the diff against the plan and repeat the static checks
after any fix; there is no instance to upgrade and no evidence to refresh.
Do not request or cite evidence. The handoff states that the change is untested
in a database and names the riskiest untested behaviour.

When GitHub publication is authorized, prepare the PR for the reviewer identified
by `ODOO_REVIEW_ASSIGNEE`. Include remaining limitations and incomplete review
coverage. Before ending, suspend the runtime with `down --keep-worktree`.
A passing test or reviewer approval does not authorize an automatic merge.
