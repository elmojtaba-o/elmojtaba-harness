# elmojtaba-harness

**A structured path from requirements to verified software.**

Choose the general edition for a product with any selected or undecided stack,
or the Odoo edition for specialized runtime and database isolation.

[العربية](README.ar.md) · [MIT license](LICENSE)

## Choose your edition

| Edition | Start here | What it provides |
| --- | --- | --- |
| **General** | [general-purpose branch](https://github.com/elmojtaba-o/elmojtaba-harness/tree/general-purpose) | Product specifications, technology decisions, delivery slices, Git workspaces and project-defined acceptance checks |
| **Odoo** | [odoo branch](https://github.com/elmojtaba-o/elmojtaba-harness/tree/odoo) | Configured Odoo installations, isolated task databases and ports, browser evidence and retained-work recovery |

The general edition helps a product owner move from specifications to a working
product without having to choose a framework first. The Odoo edition selects a
locally configured runtime. See its compatibility section for tested versions;
a selectable version is not a compatibility guarantee.

## Product delivery workflow

![Delivery workflow: define, prepare, implement, review](docs/workflow.svg)

Stages describe the work, not mandatory approval meetings. The agent uses known
requirements, proceeds on reasonable reversible decisions, and asks about
material business ambiguities. Publishing and deployment require authorization.

## Install the edition you need

General product workflow:

```bash
git clone --branch general-purpose https://github.com/elmojtaba-o/elmojtaba-harness.git elmojtaba-harness-general
python3 elmojtaba-harness-general/scripts/install.py --target /absolute/path/to/your-product
```

Odoo workflow:

```bash
git clone --branch odoo https://github.com/elmojtaba-o/elmojtaba-harness.git elmojtaba-harness-odoo
python3 elmojtaba-harness-odoo/scripts/install.py --target /absolute/path/to/your-addons
```

The target must be a Git repository. Both installers preserve existing files and
stop on conflicts. Follow the selected branch's README for runtime prerequisites
and setup. Neither installer publishes, commits or deploys your project.

## Verification and branch policy

- [General verification](https://github.com/elmojtaba-o/elmojtaba-harness/blob/general-purpose/VERIFICATION.md): real Git and subprocess checks, plus a small Python product integration.
- [Odoo verification](https://github.com/elmojtaba-o/elmojtaba-harness/blob/odoo/VERIFICATION.md): lifecycle regression checks and the documented real Odoo integration scope.

Each edition has its own code, documentation and test workflow. This default
branch presents both editions and retains the original Odoo release files for
existing users. Select an edition branch explicitly for its current implementation.

MIT covers this package. Separately installed tools retain their own licenses.
