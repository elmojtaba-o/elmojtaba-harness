# Dependencies and licensing

The MIT license applies to this repository's harness code, tests and documents.
No third-party skill text or implementation is vendored. The workflow skills in
`skills/` are supplied with this package; external delegation tools are optional.

Install dependencies separately under their respective licenses:

- Odoo and any Enterprise or third-party addons: supplied by the operator. Their
  licenses are not changed or granted by this repository. No Odoo source,
  business addons, database dump or filestore is included.
- PostgreSQL, Git, Python, Bash, Node.js/npm, curl, lsof and FFmpeg: external tools,
  not redistributed here.
- `@playwright/test` and its dependencies: installed by npm; see the dependency
  packages' license notices. `package-lock.json` records the resolved versions.
- GitHub CLI and any chosen coding-agent CLI: separate installation and account
  authorization are required. No tokens, credentials or paid subscriptions are
  bundled.

The integration test can use a separately installed Chrome browser. Browser
binaries and recordings are not part of the published source package.
