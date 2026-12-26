# The full plan

For features and larger changes, as [SKILL.md](SKILL.md#small-fix-or-full-plan) decides.
A small fix does not use this file.

1. Look up what the code answers, with the [checklists](checklists.md) for this type of change.
2. Ask the user only what is left and changes the result. This is your first reply, with
   how you read the request, the size of the plan and the mode. Correct the mode later if
   the design shows another reason.
3. Write the plan with [sources](#sources) and [strict criteria](#acceptance-criteria).
4. Give the draft to a [fresh reader](#the-fresh-reader) and correct it.
5. Show it to the user and ask for agreement and delivery.

When the user cannot answer now, go on with your recommendations: list them under **Open
decisions**, and name the decision in each criterion that rests on one. Such a plan is a
draft and never `planned`.

Keep it readable: one to three pages for one feature. State about today only what the
change rests on or must not break. When it grows longer, look for a part that users can
try alone, and make that its own issue.

## Sources

Name once the code you read, `<branch>@<commit>`: the branch the work starts from, freshly
fetched, not the files that happen to be checked out. Then every statement about how the
system works **today** carries its source:

| The statement comes from | Write |
| --- | --- |
| Code | `module/models/file.py:120`, on that commit. For Odoo's own code or another repository, name that too |
| The user | "told by the user, 2026-01-15" |
| Data | the count or value, which database, and its date |
| Nowhere: you looked and it is not there | "not found", and what you searched for |
| Nowhere yet: only a server or a person can tell | "not checked", and who can |

- Open the line before you cite it, and look for overrides of that method or view in other
  modules. The last one in the chain is what happens today.
- "Not found" is not "does not exist". Say what follows if it does exist after all.
- Planning starts no runtime. Take a count from the user or a result you already have;
  otherwise write "not checked" and the filter or query that gives it.
- What is new is marked as new, so nobody looks for it in the code.
- A sentence with "probably", "should already" or "normally" has no source yet.

## Acceptance criteria

A criterion is good when two people would test it the same way and get the same answer:

`<number>. [tag] When <role> <does this> on <a record in this state>, <what they see>.`

| Tag | Shows | Needed |
| --- | --- | --- |
| `[normal]` | what was asked for | always |
| `[refused]` | a wrong step, or a person without the right, is stopped, with the message and nothing changed | always |
| `[old record]` | a record from before the release, also one in progress | always |
| `[unchanged]` | a named screen, total or process that works as before | always |
| `[limit]` | the exact limit and one step beyond it | when there is a limit |
| `[repeat]` | the same click, job, message or import a second time | when it can happen twice |

When one that is always needed cannot exist, write one line instead, with the reason:
"No refusal: the report stops nobody."

| Too vague | Better |
| --- | --- |
| The approval works correctly | When the manager approves a submitted request, it becomes Approved and the requester gets one activity |
| Only authorised users can approve | A user who is not the requester's manager sees no **Approve** button, and the server refuses the same action called another way |
| Large orders need extra approval | With a limit of 10,000.00, an order of 10,000.00 is confirmed at once, and one of 10,000.01 waits |
| Old data is handled | A request approved before the release stays Approved, keeps its approver and date, and gets no new step |
| Nothing else is affected | The leave report for last March shows the same totals before and after |

- No "correctly", "properly", "as needed", "if possible", "handled", "supported" or "etc.".
  Each hides a question: ask it, or write the result.
- If you cannot state the result, you have an open decision, not a criterion. A number
  comes from the user, the code or the data, never from you; an invented example says so.
- Quote messages and labels as the screen will show them, in every language they need.
- Each change has a criterion and each criterion belongs to a change. Whatever was asked
  for ends as a criterion or as an exclusion.
- A weakness that exists already, such as a server that accepts what the screen hides, is
  not silently in or out: tell the user, and make it a criterion or an exclusion.
- Numbers stay when the plan changes. A criterion that goes keeps its line:
  "3. [dropped] <why>, <date>".

## What the plan holds

The points in [SKILL.md](SKILL.md#every-plan), and with them: how it works today with its
sources, the commit you read, who may see and do what when that changes, what has to be
set up before first use, and your assumptions, numbered, so that the user can refuse one.
On an issue, use the names that [saved-plan.md](saved-plan.md#what-to-take-over) reads
(**Slug**, **Base branch**, **Deliver to**, **Checking level**, which is the mode,
**Code read at**, **Agreed by**, **Open decisions**), so that another session can build
from it. The permission to publish does not belong there.

## The fresh reader

Before the user is asked to agree, start one new agent that did not hear the
conversation. Put the draft in a file outside the repository and send this brief, filled
in, and nothing else: not your reasoning, and not that you think the plan is ready.

```text
Check a plan before anybody builds it. You cannot ask its author. Read only: change no
file, branch, database or issue, and start nothing.
Plan: <file>. Code: <repository path> at <branch>@<commit>; read it with git show and
git grep on that commit, not from the checkout. Odoo source: <path>.
The request and the user's answers, word for word: <text>.
1. FACTS. Open the code for every statement about how the system works today. Answer TRUE
   (path:line), FALSE (what the code does, path:line) or NOT FOUND (what you searched).
   Look for overrides in other modules, and for anything the plan calls new that exists.
2. GUESSES. Where would you have to guess to build this, so that a wrong guess changes
   what users see, who may act, or the data? Give the line and the two ways to read it.
3. SCOPE. What was asked for and is missing without a word? What is in the plan that
   nobody asked for? Which change has no criterion, or the other way round?
4. CRITERIA. Which could two people test with different results?
What stands under Open decisions is known to be open; name it only when it is put wrongly.
Most important first. Leave out wording, layout and ideas for improvement.
Last line: READY, or NOT READY with the number of points to settle, open decisions not counted.
```

Its answers are claims. Open the code for every FALSE and NOT FOUND before you change the
plan. Correct mistakes yourself, take what only the user can decide to the user, and drop
what nobody asked for or turn it into a question. Use a second reader only when the
corrections changed what will be built.

Tell the user in a line or two what the reader found and what you changed. When no second
agent is available, go through the brief yourself and write "read only by its author" in
the plan. A reader that did not finish is not a yes, and the reader's READY is not the
user's agreement.
