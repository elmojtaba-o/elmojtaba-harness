# Development rules

This repository contains the harness, generic examples and tests only. Keep
company business code, private fixtures, runtime state, credentials, recordings
and database dumps out of commits.

Run the regression and installer suites after lifecycle or installer changes.
Their PostgreSQL/Odoo commands are fakes. Real integration is opt-in and must
create a fresh empty template; never pass a company database to a test runner.

Preserve the existing no-overwrite installer behavior, retained-state recovery,
version checks and commit-bound evidence verification. Do not claim an Odoo
version is supported merely because a mocked test passes. Nothing is merged
automatically, and nothing is published without the user's yes.
