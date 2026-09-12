# elmojtaba-harness · General edition

**From product specifications to verified software — with the stack chosen for
the product.**

A product owner can start with a problem and requirements, without choosing a
language or framework. The workflow turns those requirements into acceptance
criteria, a documented technology decision, working delivery slices and review
evidence. It also fits existing projects and already selected stacks.

[العربية](README.ar.md) · [Setup & commands](HARNESS.md) · [Odoo edition](https://github.com/elmojtaba-o/elmojtaba-harness/tree/odoo) · [MIT license](LICENSE)

## Delivery workflow

![Delivery workflow: define, prepare, implement, review](docs/workflow.svg)

Stages describe the work, not mandatory approval meetings. The agent uses known
requirements, proceeds on reasonable reversible decisions, and asks about
material business ambiguities. Publishing and deployment require authorization.

## What is included

| Layer | Responsibility |
| --- | --- |
| Product workflow | Brief, acceptance criteria, technology decision and delivery plan |
| Four portable skills | Coordinate, plan, execute and review product work |
| Git isolation | Create a task branch and separate checkout from current HEAD |
| Project-defined checks | Run your toolchain's commands with explicit time limits |
| Local evidence | Match successful checks to a clean commit and configuration |

The core uses Python's standard library and Git. It does not require a web app,
JavaScript, Odoo, a database, a browser or a particular coding-agent subscription.
Your chosen product may need additional tools. The harness does not install a
stack or provision hosting automatically.

## Get started

```bash
git clone --branch general-purpose https://github.com/elmojtaba-o/elmojtaba-harness.git
git init my-product
python3 elmojtaba-harness/scripts/install.py --target ./my-product
```

Give your coding agent the specifications and the installed product-harness skill.
Complete the brief together. If no stack is chosen, the agent evaluates the
requirements and records an appropriate choice before implementation.

The installer preserves existing files and agent rules. Conflicts stop copying
during preflight. It copies no package manifest, runtime or credentials. Add real
checks to `harness.json`, then follow [the command guide](HARNESS.md).

## Editions and verification

| Branch | Purpose |
| --- | --- |
| `general-purpose` | Technology-neutral product workflow and command runner |
| `odoo` | Odoo runtime, database isolation and browser evidence workflow |

Both editions are independent branches in this repository. The default branch
may still show the earlier Odoo release; select the edition explicitly.

Run `python3 -m unittest discover -s tests -v` to test the general edition.
See [verification scope](VERIFICATION.md). Stack-neutral describes configuration,
not a claim that every software platform has been integration-tested.
