# Development rules

This branch is the general product harness. Keep runtime and language choices
in project configuration, never hard-code a framework, database or browser.
The `odoo` branch maintains the specialized edition independently.

Preserve non-overwriting installation, isolated Git worktrees and clean-commit
evidence checks. Run `python3 -m unittest discover -s tests -v` after changes.
Do not commit credentials, customer data, generated evidence or runtime state.
Do not automatically publish, deploy, merge or delete user work.
