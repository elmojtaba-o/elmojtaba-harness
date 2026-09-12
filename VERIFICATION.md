# Verification — general edition

## Local checks

The general edition has 16 automated tests using real temporary Git repositories
and real Python subprocesses. They exercise installation, worktree creation,
passing and failing commands, timeout handling, dirty-tree refusal, stale evidence,
workspace separation, literal argument passing and preservation of existing files.

An end-to-end case installs the harness into a new repository, adds a small
Python product with behavior tests, commits the project, and records and verifies
its acceptance run through the installed runner. No mock database, Odoo runtime,
network service or model subscription is involved.

Run the suite with:

```bash
python3 -m unittest discover -s tests -v
```

GitHub Actions runs the same suite on Linux and macOS. Consult the relevant
branch's Actions result for the current published commit.

## Boundaries

- This validates harness mechanics and one small Python integration, not every
  possible stack, complex product or model's planning quality.
- Product planning is a skill-guided process, not an independently evaluated AI
  decision service. The product owner and agent must review requirements and coverage.
- Command success is local evidence, not a cryptographic attestation. It does
  not validate screenshots, videos, mutable external services or ignored files.
- The general runner creates Git worktrees only. Runtime provisioning, databases,
  ports and service cleanup belong to the selected project's tools.
- Native Windows is not validated. CI targets Linux and macOS with Python 3.10.

The specialized Odoo edition has a separate verification report on its own branch.
