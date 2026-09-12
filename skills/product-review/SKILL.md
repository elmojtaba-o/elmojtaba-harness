---
name: product-review
description: Verify a general-harness product slice against acceptance criteria and prepare an evidence-backed handoff with explicit limitations.
---

# Product review

Compare the implementation with each acceptance ID in the current slice. Check
that configured commands exercise outcomes rather than merely returning zero.
Use relevant edge cases and failure behavior; scale review to the change.

Run harness verify for the current clean commit. If it fails or behavior changes,
correct the cause and record fresh evidence. The record is a local consistency
check, not a signed attestation, environment snapshot or deployment certificate.
It cannot prove coverage, mutable external services or untracked ignored files.

Separate automated results, manual observations and untested behavior. Provide
run instructions, acceptance coverage, evidence summary and material limitations.
Report any missing external validation without presenting it as passed. Never
claim every stack or platform is tested because the runner accepts any command.

Fix findings within scope before handoff. Keep task worktrees for follow-up;
remove them only through normal Git tooling after preserving pending work and
checking branch publication. Do not automatically merge, deploy or delete work.
