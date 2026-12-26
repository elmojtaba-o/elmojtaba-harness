---
name: harness-planning
description: Turn a requested Odoo bug fix or feature into an agreed plan and acceptance criteria before harness execution.
---

# Planning

If the issue already has a plan, do not plan it again: go to
[saved-plan.md](saved-plan.md).

Open your first reply with the request in one sentence: who, on which screen or document,
gets what today, and what they should get. Requests are often dictated, so a name may be
garbled. Look up people, modules, projects and screens first, starting with the module's
`doc/screen_map.md` if it has one, and say how you read them
("I read 'leaf report' as the leave report"). Ask about a name only when nothing matches,
or when two matches would lead to different work.

Read the issue and relevant project code. Clarify only decisions that affect
behavior or scope. For bugs, obtain reproducible steps and expected behavior.
For features, specify the actors, permissions, normal paths and failure paths.

For a bug, first [check the situation](situation.md): the installed version, the other
long-lived branch, the user on the record, the view. The cause may not be in the code.
Then look for earlier fixes of the same problem in the module's history, the closed
issues and the merged PRs. When two or more fixes, plans or proposals have failed on
the same point, follow [premise.md](premise.md) before
planning another one: write down what they all assumed, and test that first.

## Small fix or full plan

Decide this after the first look at the code and say it in one line with the reason. It
is not the mode: a fast change can need a full plan, and a small fix a regular run.

- **Small fix:** one behaviour goes back to what it was meant to do, or one label, text or
  layout changes, wherever it stands, and nobody has to decide a new rule. It gets the
  short plan below: no checklists, no source for each statement, no fresh reader.
- **Full plan:** everything else. That is a feature, and also a fix that adds a stored
  field, state, approval step, job or message, changes who may see or do something,
  changes how amounts, quantities or entries come out for cases that are right today,
  corrects existing records, or removes something. Follow [full-plan.md](full-plan.md).

The user's word decides here too: "keep the plan short" or "plan this properly". "Quick"
or "fast" alone sets the mode, not the size of the plan. When a
small fix turns out to need something from the second list, say so and go on with a full
plan. An investigation gets neither: it ends in an answer.

## Every plan

Record:

1. What will change and what must remain unchanged.
2. Numbered acceptance criteria with observable assertions.
3. Existing-data effects and whether a migration is required.
4. Expected modules, test fixtures and configured Odoo version.
5. Explicit exclusions and unresolved decisions.
6. The mode and its reason (Modes in `../elmojtaba-harness/SKILL.md`).
7. The branches to deliver to and whether you may publish. Ask this as one
   question, only for what the request left open
   ([the question](../harness-execution/delivery.md#the-question)).

For a small fix keep the plan short: what changes, what must stay unchanged,
numbered acceptance criteria, the mode and the delivery, agreed in the
conversation, for a bug also the situation; add another point only when it holds something.
It can stand in your first reply. In fast mode
the criteria are not waived; they are what a later regular run or the human tester checks.

Split large work into independently reviewable issues. Obtain agreement on the
plan before starting implementation. With permission to update GitHub, place the
plan on the issue and add `planned`; otherwise deliver the plan locally. Never
mark unresolved work ready, and never start a runtime during planning.
