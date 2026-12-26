# Agent Orchestration: setup and operation

Fast mode is the default: an isolated checkout and static checks. A change to stored fields, existing data, access rights or accounting entries gets a regular run (`--regular`) with a cloned database, tests and evidence, unless the user asks for fast. The rule is in `skills/elmojtaba-harness/SKILL.md`.

This is an agent-led GitHub issue workflow, with local scripts for isolated Odoo
instances and test evidence. It is not a background queue daemon. Planning and
merge approval belong to the human; implementation, testing and review happen in
an agent session. See `skills/harness-planning` and `skills/harness-execution`.

## Requirements

- macOS or Linux, Bash 3.2+, Git with worktree support, Python 3, `curl`, `lsof`,
  `ps`, and PostgreSQL clients (`psql`, `createdb`, `dropdb`). Native Windows is
  not supported by these shell scripts.
- An existing Odoo installation and its Python environment, including `passlib`
  for Odoo 17 account reset. Set `ODOO_PYTHON` to that interpreter. Community 17.0
  was integration-tested; Enterprise and project addons must be supplied and
  validated by their operators.
- PostgreSQL access to clone/drop test databases and terminate sessions on the
  selected template. Use a separate test server/template, with no active human
  session: cloning disconnects template sessions. The scripts do not restore or
  neutralize production backups. Prepare a sanitized, neutralized template with
  outbound email/integrations disabled before selecting it.
- Node.js/npm and this repository's `@playwright/test` dependency for browser
  tests. Install with `npm ci` **inside each issue worktree**, then
  `npx playwright install chromium`. FFmpeg is required to join multiple clips.
- An authenticated `gh` CLI with permission to read issues and create/review PRs
  for the agent-led stages. Local lifecycle scripts do not create PRs.
- For the user guide PDF: the Playwright Chromium above (or `ODOO_BROWSER_CHANNEL`)
  and network access to `fonts.googleapis.com` while rendering.
- For optional delegated execution/review, install and authorize your preferred
  agent CLIs separately. The included workflow can also be driven by one agent.
  Missing independent review must be disclosed, not reported as agreement.

The four skills under `skills/` are self-contained. No third-party skill package
is required. Browser tests need the npm dependencies described above.

## Configure once

Copy `scripts/odoo-agent-config.example.sh` to
`~/.config/odoo-agent/config.sh`, then edit the paths and GitHub reviewer.
Alternatively, choose a user-owned file with `ODOO_AGENT_CONFIG`.
The config is executable shell code; scripts never auto-load config from the
repository being cloned. Keep real credentials out of Git.

The example uses defaults that respect environment overrides. Scripts source the
file automatically; before using review commands in an agent shell, load it too:

```bash
source "${ODOO_AGENT_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/odoo-agent/config.sh}"
```

| Setting | Default / purpose |
| --- | --- |
| `ODOO_REPO_ROOT` | Main checkout inferred from the script's Git repository |
| `ODOO_BIN` | Required path to installed `odoo-bin` |
| `ODOO_PYTHON` | `python3`; set to the Odoo virtualenv interpreter |
| `ODOO_ADDONS_EXTRA` | Comma-separated Enterprise/core/dependency addon paths |
| `ODOO_WORKTREE_ROOT` | `worktrees` beside the main checkout |
| `ODOO_AGENT_STATE` | `~/.odoo-agent`; one state file per issue |
| `ODOO_FILESTORE_ROOT` | macOS: `~/Library/Application Support/Odoo/filestore`; Linux: `${XDG_DATA_HOME:-~/.local/share}/Odoo/filestore` |
| `PGHOST`, `PGPORT`, `PGUSER` | `127.0.0.1`, `5432`, `odoo`; identical for all PostgreSQL/Odoo connections |
| `PGPASSWORD` | Prefer `.pgpass`; if set in config, export it |
| `ODOO_AGENT_ADMIN_PASSWORD` | `123`, reset only on the clone's `base.user_admin`; keep the local template's admin login as `admin` |
| `ODOO_BASE_REF`, `ODOO_GIT_REMOTE` | `origin/main`, `origin` |
| `ODOO_BASE_PORT`, `ODOO_PORT_SLOTS` | `8100`, `50`; exclude human port 8069 |
| `ODOO_REVIEW_ASSIGNEE` | Your GitHub username; required before handing off a PR |
| `ODOO_DELEGATE_SKILLS_ROOT` | Directory containing installed delegation skills |
| `ODOO_BROWSER_CHANNEL` | Optional installed browser channel, e.g. `chrome` |

Use absolute paths. Spaces are supported in paths and persisted state. Odoo's
`data_dir` is set to the parent of the configured `filestore` directory, so copied
attachments and the running instance use the same location. Instances bind to
`127.0.0.1`; these scripts manage local Odoo processes.

Choose a prepared template:

```bash
scripts/odoo-agent-template.sh set your_test_template
scripts/odoo-agent-template.sh check
```

Changing the pointer affects **new** issues. A retained issue resumes from its
recorded template, host and paths. Remove that issue fully and recreate it to
adopt a newer template. Do not delete an old template until its retained issues
are finished. Database names must be simple SQL identifiers; the resulting issue
name must fit PostgreSQL's 63-character limit.

Existing users can retain `ODOO_AGENT_STATE=$HOME/.odoo-agent`. Old state files
can be cleaned up and are rewritten using quoted values, but require recreation
before version-aware resume (see below). Review the
configured filestore and PostgreSQL host before cleaning an older instance:
legacy files did not persist those settings. Files produced by the old scripts
with unquoted spaces require manual repair before sourcing; do not execute a
corrupted state file.

## Select an installed Odoo version

```bash
scripts/odoo-agent-up.sh --regular 7 example-fix --odoo-version 17
scripts/odoo-agent-template.sh check --odoo-version 17
```

`17` and `17.0` mean the same stable series. For new issues, the CLI option wins
over `ODOO_VERSION`, which defaults to `17.0`. SaaS series such as `17.2` are
rejected. This selects an existing installation; it never downloads Odoo or
migrates databases.

For multiple installations, copy `scripts/odoo-agent-version.example.sh` to
`<user config directory>/versions/17.0.sh`, edit it, and add one file per desired
version. Set `ODOO_VERSION_PROFILES_DIR` to use another directory. A profile must
explicitly supply its version, `ODOO_BIN`, `ODOO_PYTHON` and `ODOO_ADDONS_EXTRA`;
it cannot silently inherit another version's paths. Set `ODOO_TEMPLATE_DB` to
pin its prepared template, or leave it unset and select a versioned pointer:

```bash
scripts/odoo-agent-template.sh set your_odoo18_template --odoo-version 18
scripts/odoo-agent-up.sh --regular 12 example-fix --odoo-version 18
```

That example requires a configured 18.0 installation/profile, explicit
`ODOO_ALLOW_UNTESTED=1` and `ODOO_ACCOUNT_MODE=preserve`. Only Odoo 17.0 has been
integration-tested. Other stable major versions are experimental candidates,
not promised compatible releases. Without that opt-in they are rejected.

Before creating the worktree, database, filestore or Odoo process, the harness:

1. Runs the selected Python/odoo-bin pair with `--version` and requires the
   requested series to match the actual result.
2. Probes `--help` for required CLI options; chooses `gevent_port` or
   `longpolling_port` according to what that installation exposes.
3. Reads the template's installed `base` module version from PostgreSQL and
   requires the same series. A mismatched/uninitialized template is rejected.

The Odoo 17 account reset remains available by default. For every other series,
account mode must be `preserve`: no password hashing, password SQL update or 2FA
change is attempted. Prepare suitable test credentials on those templates and
write appropriate acceptance specs. The included sample spec tests login on Odoo 17; selecting a version does not
port a project's addons, views or tests. Point `ODOO_BASE_REF` at compatible addon code
when necessary. Compatible CLI flags and a matching base version are necessary
checks, not proof of full framework compatibility.

State now persists the selected/detected version, Python path, binary path,
addon paths, account mode, template module version, filestore and DB connection
identity. Resume without a flag reuses those saved values, even if profiles have
since changed. Passing a different `--odoo-version` is rejected. Runtime and
template versions are probed again: replacing the runtime in place or changing
the template's installed base version blocks resume before allocating resources.
This pins paths and reported versions, not the content of every addon file.

The unversioned legacy template pointer is a fallback for **17.0 only**.
Versioned pointers are independent (`template-17.0`, `template-18.0`, etc.). An
explicit `ODOO_TEMPLATE_DB` still overrides pointers, except that a version profile
clears it first; there, use a separate `ODOO_AGENT_STATE` with its own pointer. Pre-version state can be
cleaned up, but cannot be silently resumed because it lacks an attested Python/
addon identity: preserve any work, finish cleanup, then create a new versioned
instance. Do not hand-edit a version field to bypass that check.

## Plan and run

Create GitHub labels `planned` and `needs-planning` if missing. In a planning
session, agree on reproduction steps, acceptance criteria and scope, then label
the issue `planned`. Start the execution session with “Work the queue” or
“Start issue N”. The agent follows the pipeline skill, and takes the label off when
the work starts (`skills/harness-planning/saved-plan.md`).

The local lifecycle is:

```bash
scripts/odoo-agent-up.sh --regular 7 example-fix
# Work only in the printed worktree. Install its JS dependencies and write tests.
# Commit implementation and specs on the issue branch before recording evidence.
scripts/odoo-agent-evidence.sh 7 tests/example.spec.ts
scripts/odoo-agent-evidence.sh 7 --verify
scripts/odoo-agent-down.sh 7 --keep-worktree
```

`up` creates branch `issue-7-example-fix`, clones `<template>_i7`, and allocates
HTTP `8100 + 2*(7 % 50)` plus the following gevent port. Both ports are checked.
Per-issue and allocation locks prevent conflicting script operations sharing the
same state directory. Use one state directory for a managed pool.

Startup succeeds only if the process stays alive and the login endpoint responds
successfully within the readiness window (60 attempts by default; configure
`ODOO_READY_ATTEMPTS` and `ODOO_READY_INTERVAL` when necessary). This checks HTTP
readiness, not business correctness; the acceptance spec checks authentication
and the intended behavior. The password reset and 2FA removal, when enabled, happen on the clone only.

If startup fails, the script stops its recorded process and drops its runtime
DB/filestore. It retains the checkout and state for logs, repair and retry. Read
`.agent-odoo-start.log` and `.agent-odoo.log` in that checkout. A cleanup failure
preserves recovery state and is reported. No unrelated listener is killed just
because it occupies a port.

## Fast mode

```bash
scripts/odoo-agent-up.sh 7 example-fix --fast
```

`--fast` creates the branch and worktree and nothing else: no template probe,
database clone, filestore copy or server. The template name and Odoo runtime
must still be configured, because they are recorded for a later regular run.
The state is saved as suspended with `MODE=fast`; evidence recording is refused.
Changes made this way are untested in a database and must be reported that way.
Running `up 7 example-fix --regular` promotes the issue to a regular
instance on the same checkout. `down` behaves as usual.

## Resume or finish

After `down --keep-worktree`, the state is **suspended**, not deleted. To resume:

```bash
scripts/odoo-agent-up.sh --regular 7 example-fix
```

This reuses the existing checkout/branch, including uncommitted edits, and
rebuilds the database from its recorded template. Test database changes are not
preserved; recreate fixtures and upgrade changed modules before rerunning tests.
A different slug is rejected. An already-running instance must be suspended
before it can be recreated.

After the reviewer merges the PR and remote refs have been updated:

```bash
scripts/odoo-agent-down.sh 7
```

Normal cleanup keeps state and checkout if changes or commits not known to be
pushed remain. Pushed means that some remote branch has them, as last fetched; the
issue's own remote branch may already be deleted. Git removal errors
are reported, never retried with `--force` automatically. Explicit `--force`
permits discarding local work; use it only when that is intended. A local branch is
deleted only when a remote branch other than its own has its commits, or with force.

SIGKILL, host power loss and disk failures cannot execute shell cleanup traps.
If a lock remains, inspect its PID and confirm no operation is alive before
removing that specific lock directory. Then run `down --keep-worktree` to recover
recorded resources. If a process no longer matches its saved command, investigate
rather than killing its PID. Never remove all state files as a reset procedure.

## Health and leftovers

```bash
python3 scripts/odoo-agent-health.py check
python3 scripts/odoo-agent-health.py templates --base origin/UAT
python3 scripts/odoo-agent-health.py leftovers
```

All three only read; database sessions are opened read-only and no option deletes
anything. They use the settings of the other scripts and need Python 3.10 or newer.

`check` reports whether this copy of the harness is the newest, whether the target
repository is set, whether Odoo, PostgreSQL, the template and the ports are ready, how
the module versions of the template compare with `ODOO_BASE_REF`, and whether the disk
has room for one copy. The settings, the target and the Odoo runtime are judged by the same
functions that `up` uses. It contacts the Git remotes of the harness and of the target
repository and `gh`, nothing else. Exit code 0 means that a regular run can start, 1 that
something stops it, 2 that it could not look. `templates` ranks the local databases against
a branch (1: none fits).

`leftovers` covers the configured state folder, those named `.odoo-agent*` beside it and
in the home folder, the worktrees of the target repository, all databases of the
configured server and the filestore folder. It names what is larger than 50 MB and counts
the rest; `--all` names everything. An item is "safe to remove" only when all of this holds:

- Checkout: clean, no unfinished merge, merged into a branch that the remote still has, not
  used for two days, no program in it, no file that exists only there.
- Issue record: its checkout is gone, its own branch is merged or gone, and its Odoo and
  its database are not in use.
- Database: `up` made it, nobody used it for seven days, no program is connected to it or to
  a copy beside it, no other record names it, and no issue starts from it.

Everything else is under "Look first" or "Keep" with the reason. `leftovers --commands`
prints the command for each safe item, with the settings it needs, and leaves running them
to you. Databases that the harness did not make are listed by the first part of their name
and never proposed.

It cannot see everything: a commit that no branch has any more, after `reset`, `commit
--amend` or work on a detached HEAD, goes with the checkout, a database that somebody only read looks unused, and programs of other
users of the computer are not visible.

Run from the harness's own checkout, `up` now refuses to start while `ODOO_REPO_ROOT` is
not set, because the issue would be made in the harness itself.

## Evidence contract

Each attempt removes the prior success video and metadata **before testing**.
The spec must pass, record a nonempty video, and start/end at the same clean Git
commit. A dirty checkout is rejected; commit the spec along with the code.
Changes to Git-ignored runtime data are outside the clean-checkout assertion.

The pair in `evidence/` is:

- `issue-N-success.webm`
- `issue-N-success.json`: tested commit, issue, DB, spec, UTC timestamp, SHA-256
  of the video.

Run `evidence.sh N --verify` immediately before attaching both files to a PR. It
checks the current clean commit and video digest. A later commit or tampered
video fails verification. The scripts do not upload evidence or enforce GitHub
branch protection; the orchestrator must run this gate before sharing. A crash
between publishing the two files leaves an unverifiable pair, not valid evidence.

## Static checker

```bash
git fetch origin
python3 scripts/odoo-agent-check.py check --base origin/main
```

Needs Git 2.38 or newer and Python 3.10 or newer, and no Odoo, database or network.
It reads the repository through Git, writes its trial merge to a temporary object
store, and leaves the checkout, index and branches alone; hooks do not run. Clean
filters of the repository itself (Git LFS, for example) do run, as with `git add`.
Files outside any module are named and not checked. Python files are compiled
by Odoo's interpreter: `--python`, else `ODOO_PYTHON`, else the one saved in the
issue's state. With none of them it uses the running Python and says so, because a
newer Python accepts syntax that Odoo's cannot load. If Odoo's Python is the newer
one, run the checker with it.

Exit code 0 means no new problem, 1 new problems, 2 that it could not run. Treat 2
as a failure. It knows only the modules of this repository: it cannot tell whether a
field, method or view of Odoo itself exists. `scan <branch>` lists existing problems.

## User guide

Each PR carries an end-user guide. The source is a local HTML file made from
`scripts/odoo-agent-guide-template.html`; the A4 PDF is committed with the
module; the PR comment is generated from the same HTML:

```bash
python3 scripts/odoo-agent-guide.py new 7 evidence/issue-7-guide.html
python3 scripts/odoo-agent-guide.py render 7 evidence/issue-7-guide.html your_module/doc/guides/issue-7-guide.pdf
python3 scripts/odoo-agent-guide.py comment 7 evidence/issue-7-guide.html your_module/doc/guides/issue-7-guide.pdf evidence/issue-7-guide-comment.md
python3 scripts/odoo-agent-guide.py post evidence/issue-7-guide-comment.md --pr 42
```

Render before recording evidence, so the PDF is in the tested commit. `render`
refuses unfilled placeholders, code terms, a missing untested notice on a fast
issue, fonts that did not load and content wider than the page. `comment` links
the PDF at a pushed commit; `post` creates or updates one marked comment per PR
or issue. The rules for the content are in
`skills/harness-execution/user-guide.md`.

## Verify the harness without Odoo

```bash
python3 -m unittest discover -s tests/harness -v
```

These regression tests run the actual Bash scripts and real temporary Git
worktrees, with fake PostgreSQL, Odoo, HTTP and video commands. They cover failure
cleanup, readiness failure, retain/resume, dirty work preservation, Git refusal,
port collisions, path quoting and evidence invalidation/verification. They do not
prove real Odoo startup, PostgreSQL authentication, browser codecs or business
flows; run a disposable integration instance before deployment.

## Optional real Odoo integration check

After installing Odoo/PostgreSQL and Playwright, run:

```bash
python3 tests/harness/run_odoo_integration.py \
  --odoo-bin /absolute/path/to/odoo-bin \
  --odoo-python /absolute/path/to/odoo-venv/bin/python \
  --playwright-root /absolute/path/to/node_modules/playwright \
  --output /absolute/path/to/local-results
```

This opt-in test creates a **new empty** template with `base` and `web`, performs
an actual Chrome login and video recording, suspends/resumes the instance, checks
authentication again, and removes its generated database/worktree/template. It
uses PostgreSQL connection variables and local ports 18014/18015. It never takes
an existing template as input. It validates the harness, not project business
workflows or Enterprise-specific modules. Chrome must already be installed.

## Sharing this workflow

Distribute scripts (including the shared helper and Python evidence helper),
configuration example, workflow skills, Playwright config and test dependencies.
Keep project business rules and private fixtures outside the public package. Supply sanitized
fixtures, review third-party skill licenses, and choose a license for your own
code. Do not redistribute company databases, filestores, secrets or Enterprise
source. Use `scripts/install.py` to copy the package into a target repository. This
is an agent-led workflow, not a standalone queue service.
