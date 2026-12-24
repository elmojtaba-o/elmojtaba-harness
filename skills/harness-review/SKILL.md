---
name: harness-review
description: Review harness changes, verify findings and refresh evidence before a human PR handoff.
---

# Review and handoff

Run `odoo-agent-check.py check` against each target branch, at the start and again
after every fix; its result belongs in the PR body
(`../harness-execution/delivery.md`). In a regular run, review before recording the
evidence where you can, because every later commit makes it stale.

## The reviewer

The agent that wrote the code does not review it, in both modes. Start a fresh agent
with read-only access, or review yourself when another agent wrote the code. Where
independent reviewers are configured, use them with the same brief. Give the reviewer
this brief with the row below that fits the change, and nothing else: not your
reasoning, and not that you think it is fine.

```text
Review the change in <worktree>, branch <branch>, against origin/<each target>.
Read only: change no file, branch or database. Plan: <text or link>. Rules: <files>.
1. Write the one fact that makes this change safe: "It is safe because ...". Take the one
   that does the most damage if it is false. Prove it on every target branch: run the
   command or read the code whose result would be different if it were false, and show
   that result. "Nothing else uses it" needs one search for each way to use it, and each
   search must first find a use that you know. Usual fact here: <row of the table>.
2. Compare the diff with every acceptance criterion, with what must stay unchanged and
   with the exclusions.
3. Report a finding only with its proof: the command and its real output, or path:line
   with the input that breaks it and what the user then sees. Put every other doubt in
   one line under "Not proven".
Last line: SAFE, NOT SAFE or NOT PROVEN, with the fact.
```

| The change | The fact is often |
| --- | --- |
| removes or renames a field, method or external id | nothing else names it: attribute reads, the name as a string in search domains some lines below the model, dotted paths, XML, JavaScript, tests |
| carries a migration | it runs, because its version is above the installed one on every target, and it touches only the records it means |
| overrides a method | every other override in the chain still runs, and all callers still fit |
| hides or allows an action | the server refuses it too, not only the button |
| changes a view | the element it points to still exists in the form that the user really gets |

## What to accept

Run the proof again yourself before you act on it. A finding without real output is a
claim: reproduce it or refute it, and fix only what you reproduced. A reviewer that could
not run commands, or that says "looks good" without the fact and its proof, has not
finished. Missing, timed-out or quota-limited reviews are incomplete reviews, not
agreement. When no second agent is available, use the brief yourself and write "reviewed
only by its author" in the PR and the report.

When the fact cannot be proven without a database, it is the riskiest untested behaviour
of a fast change, and the PR names it. In a regular run, prove it in the issue instance.

Preserve the probe and rerun it after the change. Distinguish confirmed defects, refuted
claims and unresolved decisions. Do not weaken acceptance criteria to make a test pass.

## After the review

After a review fix, upgrade affected modules in the issue instance, rerun tests,
update the user guide when the fix changes anything it says, commit the updated
code, spec and guide PDF, and re-record/verify the evidence. Check that any
configured CI refers to the current commit. Avoid endless review loops:
a repeated unresolved finding should return to the requester with the evidence.

In fast mode, repeat the static checks after any fix and update the guide as above;
there is no instance to upgrade and no evidence to refresh.
Do not request or cite evidence. The handoff states that the change is untested
in a database and names the riskiest untested behaviour.

When GitHub publication is authorized, in the plan or since, prepare the PR for
the reviewer identified by `ODOO_REVIEW_ASSIGNEE`. Include the fact and its proof,
remaining limitations and incomplete review coverage. Post or update the user guide comment on each PR of the issue, and on
its GitHub issue when there is one (`../harness-execution/user-guide.md`); the
comment's PDF link must point at a pushed commit. Before ending, suspend the
runtime with `down --keep-worktree`.
A passing test or reviewer approval does not authorize an automatic merge.
