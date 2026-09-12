---
name: product-execution
description: Implement an agreed software delivery slice in a general-harness workspace using the project's selected tools and acceptance checks.
---

# Product execution

Read the brief, architecture and active slice. If the stack is undecided, resolve
that decision through product planning before generating framework scaffolding.
Prefer a new task worktree when isolation helps. Commit the installed harness
and planning baseline first so the new worktree contains them. Use the start
command documented in HARNESS.md or the environment's existing worktree tools.

Implement the selected slice end to end. Use the project's own toolchain. The
harness isolates Git only: provision separate test data, service namespaces or
ports when services need them, and document cleanup. Do not point test setup at
production. A service-free library or CLI needs no database or browser.

Maintain acceptance coverage alongside behavior. Run focused checks while
iterating, fix actual failures, and review the diff. Before recording final
evidence, commit the intended code and tests, then run harness check and verify.
Exclude generated build outputs through intentional project ignore rules.
Configure commands to terminate and clean up any services they start.

Use browser recordings for interactive flows when helpful; use CLI output, API
assertions, native tooling or numerical checks as appropriate. The general
runner records command success; it does not authenticate screenshots or videos.
Do not reuse evidence after code changes. Finish with product review and a
concise report. Publication and deployment follow actual user authorization.
