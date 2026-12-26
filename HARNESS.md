# Using the installed harness

Fast mode is the default: an isolated checkout and static checks. A change to stored fields, existing data, access rights or accounting entries gets a regular run (`--regular`) with a cloned database, tests and evidence, unless the user asks for fast. The rule is in `skills/elmojtaba-harness/SKILL.md`.

Read `skills/elmojtaba-harness/SKILL.md` with your coding agent. Planning,
execution and review skills are included; external skill packages are optional.
The upstream setup guide is https://github.com/elmojtaba-o/elmojtaba-harness.

## Regular workflow

1. Copy `scripts/odoo-agent-config.example.sh` to a trusted user configuration
   file (`~/.config/odoo-agent/config.sh` by default) and set your paths.
2. Select a sanitized, neutralized template. Never use an active production
   database as the template: cloning terminates its sessions.
3. To select installed versions, configure `versions/17.0.sh` beside the user
   config using `scripts/odoo-agent-version.example.sh`. Only 17.0 is tested.
   `scripts/odoo-agent-health.py check` tells whether the setup is complete.
4. Commit these installed scripts, skills and test scaffold to the branch new
   issue worktrees should use. Set `ODOO_BASE_REF` if it is not `origin/main`.
5. Plan a GitHub issue with explicit acceptance criteria, or take over the agreed plan
   it already carries (`skills/harness-planning/saved-plan.md`). A feature or larger change
   gets the full plan (`skills/harness-planning/full-plan.md`), a small fix a short one. For a bug, check the
   situation first (`skills/harness-planning/situation.md`). Then start it with
   `scripts/odoo-agent-up.sh --regular <issue> <slug> --odoo-version 17`.
6. Use the printed worktree. Run `npm ci` there and install a Playwright browser,
   or set `ODOO_BROWSER_CHANNEL=chrome` for an installed Chrome. The sample test
   only proves login; add your own behavior tests.
7. Check the change against its target branch with
   `scripts/odoo-agent-check.py check --base origin/main`, let an agent that did not
   write it review it (`skills/harness-review/SKILL.md`), then write the end-user guide and render its PDF into the module:
   `scripts/odoo-agent-guide.py new|check|render` (see
   `skills/harness-execution/user-guide.md`).
8. Commit code, specs and the guide PDF, record evidence, verify it, and suspend
   the runtime: `scripts/odoo-agent-evidence.sh <issue> tests/harness-login.spec.ts`,
   `scripts/odoo-agent-evidence.sh <issue> --verify`, then
   `scripts/odoo-agent-down.sh <issue> --keep-worktree`.
9. After an authorized PR is opened and pushed, post the guide on it with
   `scripts/odoo-agent-guide.py comment` and `post`, and on the GitHub issue
   when there is one. Posting again updates the same comment.

Fast mode: `scripts/odoo-agent-up.sh <issue> <slug> --fast` creates the branch
and worktree only, with no database, server, tests or evidence. Changes made
this way are untested and must be reported as such. Running `up --regular` promotes the issue to a regular instance. A fast-mode guide keeps its
"Not tested yet" notice.

Every change, fast or regular, passes `scripts/odoo-agent-check.py` before its PR.
The plan records the target branches and whether the agent may push and open the
PRs; see `skills/harness-execution/delivery.md`.

`scripts/odoo-agent-health.py leftovers` lists old issue records, databases and
checkouts; it removes nothing (`skills/elmojtaba-harness/upkeep.md`). What a task taught
goes into the module's `doc/screen_map.md` (`skills/elmojtaba-harness/lessons.md`).

The harness never automatically merges PRs. Publishing requires authorization.
Existing repository rules remain authoritative; this installer does not replace
AGENTS.md or configure global credentials. It does not install or migrate Odoo.
