# General product harness

Start with `docs/product/brief.md`, even when no technology has been selected.
The supplied product-harness skill guides specification, technology decisions,
delivery and review. Skills install under `.agents/skills/`; other agents can
read these Markdown instructions explicitly if they use a different discovery path.

## Setup

The runner requires Python 3.10+ and Git. Your product's runtime is separate.
Complete the brief, record the chosen approach in `docs/product/architecture.md`,
and define slices in `docs/product/plan.md`. No particular language, service,
framework, account, cloud provider or database is required by the harness.

Set real check commands in `harness.json`. Commands run from the repository root
as argument arrays without an implicit shell. This example is for a Python
project that already has tests; replace it for your product:

```json
{
  "schema_version": 1,
  "checks": [
    {
      "name": "acceptance",
      "command": ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
      "timeout_seconds": 300
    }
  ]
}
```

Only run trusted project commands. They execute with your account's permissions
and inherited environment. Do not put secrets in command arguments or config.
Checks must finish; they are not a background service supervisor. If a check
spawns processes, it owns their cleanup, including when interrupted or timed out.

Commit the baseline and use a new path outside the repository for task isolation:

```bash
python3 scripts/harness.py start first-slice --path ../product-first-slice
```

The task starts from current HEAD on a new `task/first-slice` branch. It creates
only a Git worktree; it does not copy credentials, install dependencies or clone
databases. Follow your architecture document for runtime setup and isolation.
To resume, return to the same worktree; there is no automatic reset or deletion.

## Verify a delivery

After implementation and focused testing, commit code, tests and configuration:

```bash
python3 scripts/harness.py check
python3 scripts/harness.py verify
```

An empty check list, command failure, timeout, dirty tree or HEAD change fails.
Each new check attempt invalidates previous success first. Passing records live
in local Git metadata, keyed by workspace, and include the commit, configuration
hash, check names, exit codes and time. They are not copied into commits or pushed.
Verify matches those fields to the current clean checkout.

Evidence confirms configured commands passed. It does not prove test quality,
capture the dependency environment, sign results, verify video contents or cover
ignored files and mutable services. Record runtime versions in the architecture
document and retain appropriate logs or demonstrations separately. Run one
evidence attempt per workspace at a time. Review acceptance coverage before handoff.

No command pushes, opens issues, merges, deploys, kills services or deletes
worktrees. Use normal project tooling for these actions when authorized.
