# Dependencies and licensing — general edition

The MIT license applies to this repository's harness code, tests and documents.
No third-party skill text or implementation is vendored. The workflow skills in
`skills/` are supplied with this package; external delegation tools are optional.

Install dependencies separately under their respective licenses:

- Git and Python: external prerequisites, not redistributed here. The core
  runner and installer use only Python's standard library.
- Product-specific languages, frameworks, test tools, browsers, databases and
  hosting services: selected and installed separately under their own licenses.
- GitHub CLI and any chosen coding-agent CLI: separate installation and account
  authorization are required. No tokens, credentials or paid subscriptions are
  bundled.

No product runtime, database, browser, recording or third-party skill text is
included. The specialized edition is maintained separately on the `odoo` branch.
