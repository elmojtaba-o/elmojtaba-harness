---
name: product-harness
description: Turn product specifications into a working software product with this harness, including technology selection when none is chosen, delivery slices and acceptance evidence. Use for a product build or planned task using the general harness.
---

# Product harness

Read the repository instructions and HARNESS.md. This workflow supports an
undecided stack, an existing codebase, and an already selected technology.
Do not replace an existing stack merely because a different one is familiar.

For specifications or an undecided approach, use [product planning](../product-planning/SKILL.md).
For a delivery slice, use [product execution](../product-execution/SKILL.md).
For acceptance and handoff, use [product review](../product-review/SKILL.md).

Keep the work proportional: a small change can use a short plan; a new product
needs a brief and recorded architecture decision. Missing technical preferences
are an invitation to exercise engineering judgment, not to demand framework
choices from a product owner. Only unresolved business constraints that change
the outcome need a question. Continue independent work while answers are pending.

The harness runs project-defined commands; it is not an autonomous model server,
runtime installer or deployment platform. Choose tools available in the current
environment. Parallel agents are optional and subject to the user's environment
and authorization. Never assume another paid agent or external service exists.
