# elmojtaba-harness · Odoo edition

Fast mode is the default: an isolated checkout and static checks. A change to stored fields, existing data, access rights or accounting entries gets a regular run (`--regular`) with a cloned database, tests and evidence, unless the user asks for fast. The rule is in `skills/elmojtaba-harness/SKILL.md`.

An agent-led workflow for planned GitHub issues in **isolated local Odoo
instances**. Each issue gets its own Git worktree, database and ports. Passing
browser evidence is tied to the tested commit and verified before review.

Configure the installed Odoo version for each task. The harness checks runtime
and template versions before allocating resources. It selects installations;
it does not download Odoo, migrate databases or port addons. See the
[compatibility section](#compatibility) for the actual validation scope.

[العربية](README.ar.md) · [Detailed setup](SETUP.md) · [General edition](https://github.com/elmojtaba-o/elmojtaba-harness/tree/general-purpose) · [License](LICENSE)

## Workflow

![Delivery workflow: define, prepare, implement, review](docs/workflow.svg)

An unresolved requirement returns to planning. The workflow never automatically
merges a pull request. Publication requires the user's authorization.

- **A plan is made once.** When the issue already carries an agreed plan from another
  session, the agent checks that it is ready, builds from it, asks only for what is
  missing, and takes the `planned` label off when the work starts.
  [Saved plans](skills/harness-planning/saved-plan.md).
- **A larger change gets a full plan, a small fix a short one.** For a feature the agent
  goes through a checklist for that type of change, gives a source for every statement
  about how the system works today, and writes criteria for the normal case, the refused
  case, old records and what must stay unchanged. An agent that did not hear the
  conversation then looks for guesses and wrong facts before you agree.
  [Which is which](skills/harness-planning/SKILL.md) · [Full plan](skills/harness-planning/full-plan.md).
- **A bug report is checked before the code.** The agent first rules out an
  installed version that differs from the code, a fix that exists on the other long-lived branch, a record that
  belongs to an archived or duplicate user, and a view that hides the field.
  [The checks](skills/harness-planning/situation.md).
- **The reviewer did not write the code.** They prove the one fact that makes the change
  safe, and a finding counts only with its real output.
  [Review](skills/harness-review/SKILL.md).

## Install in your addon repository

```bash
git clone --branch odoo https://github.com/elmojtaba-o/elmojtaba-harness.git
python3 elmojtaba-harness/scripts/install.py --target /absolute/path/to/your-addons
```

The installer copies scripts, four workflow skills and a minimal Playwright
scaffold, plus separate harness license/dependency notices. It does not replace `AGENTS.md`, modify global settings, install tools,
commit or push. Conflicting files cause a preflight failure before any copying.
For an existing JS/test setup, use `--skip-test-scaffold` and merge the package's
Playwright configuration/dependency into your own setup manually.

Read the installed `HARNESS.md`, then commit the installed files to the base
branch from which your issue worktrees will be created.

## Configure and run

Prepare a **sanitized, neutralized test template**, separate from production.
The clone operation terminates connections to that template. No Odoo database
or credentials are supplied by this package.

Copy `scripts/odoo-agent-config.example.sh` to
`~/.config/odoo-agent/config.sh` and edit the paths. Required tools: Bash, Git,
Python, PostgreSQL clients, curl/lsof/ps, Node/npm and an installed Odoo runtime.
FFmpeg is needed for multiple video clips. GitHub operations require an
authenticated `gh` CLI. See [SETUP.md](SETUP.md) for exact requirements.

From the configured addon repository:

```bash
scripts/odoo-agent-template.sh set your_test_template --odoo-version 17
scripts/odoo-agent-up.sh --regular 7 example-fix --odoo-version 17
```

Use the printed worktree, install its test dependencies with `npm ci`, and
install a browser with `npx playwright install chromium` (or configure an
installed Chrome). Write and commit your implementation and acceptance spec.

```bash
scripts/odoo-agent-evidence.sh 7 tests/harness-login.spec.ts
scripts/odoo-agent-evidence.sh 7 --verify
scripts/odoo-agent-down.sh 7 --keep-worktree
```

The sample spec checks login only. Your feature or bug needs its own assertions.

## Static check and delivery

Before a PR, one command merges the change into its target branch in a temporary
place and reports what that would break: code Odoo's Python cannot load, undefined
names, methods defined twice, files Odoo never loads, unknown external ids, models
without an access rule, a version already taken and migrations that would never run.
Problems already on the branch are counted, not reported.

```bash
git fetch origin
python3 scripts/odoo-agent-check.py check --base origin/main
python3 scripts/odoo-agent-check.py twin --base origin/UAT --other issue-7-example-fix --other-base origin/main
python3 scripts/odoo-agent-check.py scan origin/main
```

`twin` tells whether the same change on a second branch is really the same, and
`scan` lists what is already wrong. The plan records once which branches the change
goes to and whether the agent may push and open the PRs when the checks pass.
[Delivery in full](skills/harness-execution/delivery.md).

## Health check, cleanup report and screen maps

```bash
python3 scripts/odoo-agent-health.py check
python3 scripts/odoo-agent-health.py templates --base origin/UAT
python3 scripts/odoo-agent-health.py leftovers
```

`check` says whether work can start on this computer: settings, Odoo, PostgreSQL, disk,
ports, whether the harness itself is out of date and whether the template database is
older than your branch. `templates` finds the local database that fits a branch.
`leftovers` lists old issue records, databases and checkouts with the reason why each is
safe to remove or not. None of them changes anything; you decide what goes.
[Upkeep in full](skills/elmojtaba-harness/upkeep.md).

A module can carry a one-page `doc/screen_map.md`: how to reach its screens, how to test
them and what usually goes wrong. Agents read it first, and add what a task taught them.
[Lessons and screen maps](skills/elmojtaba-harness/lessons.md).

## User guide on every PR

Before recording evidence, the agent writes an end-user guide for the change
from a template (white page, black text, IBM Plex, bilingual labels in bordered
chips) and prints it to an A4 PDF committed with the module. After each PR is
opened, the same guide is posted as text in a comment on the PR, and on the
GitHub issue when there is one, with a link to the PDF at its commit:

```bash
python3 scripts/odoo-agent-guide.py new 7 evidence/issue-7-guide.html
python3 scripts/odoo-agent-guide.py render 7 evidence/issue-7-guide.html your_module/doc/guides/issue-7-guide.pdf
python3 scripts/odoo-agent-guide.py comment 7 evidence/issue-7-guide.html your_module/doc/guides/issue-7-guide.pdf evidence/issue-7-guide-comment.md
python3 scripts/odoo-agent-guide.py post evidence/issue-7-guide-comment.md --pr 42
```

Rendering uses the project's Playwright and needs network access to Google
Fonts. Posting needs an authorized `gh` and the user's approval to publish. A
fast-mode guide says the change is untested. [The step in full](skills/harness-execution/user-guide.md).
`up --regular` with the same issue and slug resumes the retained checkout with a fresh DB.
After review/merge, `down 7` performs final cleanup; it preserves uncommitted or
unpushed work and never silently escalates to force.

## Multiple Odoo installations

Put a trusted profile at `~/.config/odoo-agent/versions/17.0.sh`, based on
`scripts/odoo-agent-version.example.sh`. Each profile explicitly selects the
Odoo binary, Python interpreter, addon paths and template. Then:

```bash
scripts/odoo-agent-up.sh --regular 12 another-fix --odoo-version 18
```

For a non-17 profile, this requires `ODOO_ALLOW_UNTESTED=1` and
`ODOO_ACCOUNT_MODE=preserve`. Account reset is validated only on 17.0. The
harness checks the actual runtime and template versions before allocation and
saves their identity for resume. Matching versions do not establish addon
compatibility. [Full version-selection contract](SETUP.md#select-an-installed-odoo-version).

## Compatibility

Odoo 17.0 Community is the version validated through real integration tests.
Other configured stable major versions remain experimental and require explicit
opt-in. Runtime selection does not certify framework or custom-addon compatibility.
The edition is not restricted by its name to one Odoo release, but it does not
claim untested releases are supported.

## Tests and limits

```bash
python3 -m unittest discover -s tests/harness -v
python3 -m unittest discover -s tests/installer -v
```

Regression tests use real Git worktrees with fake Odoo/PostgreSQL/video tools.
The opt-in [integration runner](tests/harness/run_odoo_integration.py) creates a
new empty Odoo database, tests browser login/evidence and retain/resume/cleanup,
and removes the generated resources. It never accepts an existing database as
its template input. See [verification details](VERIFICATION.md).

macOS and Linux are the intended hosts. No native Windows support, production
business-flow certification, background queue daemon, or Odoo source is included.

MIT for this package; externally installed dependencies keep their own licenses.
See [THIRD_PARTY.md](THIRD_PARTY.md).
