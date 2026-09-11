# Verification

## Release verification (2026-09-11)

A clean local clone passed `npm ci` with the pinned Playwright 1.63.0 dependency,
23 harness tests, four installer tests, and all six real Odoo 17.0 integration
checks (including one actual browser test). Generated databases and worktrees
were removed and the clean checkout had no tracked modifications. The installer
notice-copy change was additionally checked with its full four-test suite.

## Automated regression coverage

The harness suite contains 23 tests using actual shell scripts and Git worktrees
with fake database, Odoo, HTTP and video commands. Coverage includes:

- Keep/resume/final cleanup, failure recovery and readiness failure.
- Preserving user edits and refusing implicit force or conflicting ports.
- Version/profile selection, runtime/template mismatches and retained identity.
- Experimental-version opt-in, account preservation and event-port detection.
- Invalidating old evidence, checking clean commits and video hashes.

The installer suite contains four tests for repeatable installation, conflict
preflight, existing instructions and destination links/non-directory parents.
These tests do not require PostgreSQL or an AI account.

## Real integration

Odoo 17.0 Community on macOS was tested with a generated empty `base` + `web`
template, never a copy of a company database. The integration runner checks actual
startup, browser login and evidence verification, suspension, resume/login, and
final database/worktree cleanup. The generated template is then removed.

Only 17.0 has real integration coverage. Mocked 16/18 version-selection scenarios
do not establish framework or addon compatibility. Native Windows and production
business workflows are not tested. Linux/macOS regression CI is configured; check
the repository's Actions page for actual run status.

Recordings and runtime logs are retained locally by the operator, not published
in this repository. See SETUP.md for the opt-in integration command.
