---
name: harness-planning
description: Turn a requested Odoo bug fix or feature into an agreed plan and acceptance criteria before harness execution.
---

# Planning

Read the issue and relevant project code. Clarify only decisions that affect
behavior or scope. For bugs, obtain reproducible steps and expected behavior.
For features, specify the actors, permissions, normal paths and failure paths.
Record:

1. What will change and what must remain unchanged.
2. Numbered acceptance criteria with observable assertions.
3. Existing-data effects and whether a migration is required.
4. Expected modules, test fixtures and configured Odoo version.
5. Explicit exclusions and unresolved decisions.

In fast mode keep the plan short: what changes, what must stay unchanged, and
numbered acceptance criteria, agreed in the conversation. Record the mode in the
plan. The criteria are not waived; they are what a later regular run or the
human tester checks.

Split large work into independently reviewable issues. Obtain agreement on the
plan before starting implementation. With permission to update GitHub, place the
plan on the issue and add `planned`; otherwise deliver the plan locally. Never
mark unresolved work ready, and never start a runtime during planning.
