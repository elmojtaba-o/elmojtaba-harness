# Verification

## Release verification (2026-09-11)

A clean local clone passed `npm ci` with the pinned Playwright 1.63.0 dependency,
23 harness tests, four installer tests, and all six real Odoo 17.0 integration
checks (including one actual browser test). Generated databases and worktrees
were removed and the clean checkout had no tracked modifications. The installer
notice-copy change was additionally checked with its full four-test suite.

## Automated regression coverage

The harness suite contains 93 tests using actual shell scripts and Git worktrees
with fake database, Odoo, HTTP, video and `gh` commands. Coverage includes:

- Keep/resume/final cleanup, failure recovery and readiness failure.
- Preserving user edits and refusing implicit force or conflicting ports.
- Version/profile selection, runtime/template mismatches and retained identity.
- Experimental-version opt-in, account preservation and event-port detection.
- Invalidating old evidence, checking clean commits and video hashes.
- User guide: template start per mode, refusal of placeholders, code terms and a
  wrong untested notice, the Markdown comment, the PDF link at a pushed commit,
  and posting that creates once and then updates the same comment.
- Static checker: every check fails on a seeded mistake and stays quiet on a sound
  change, merges that Git resolves on its own but that break the code, a check that
  could not run never passing, an untouched repository, and the comparison of a
  change on two branches.
- A second target branch of an issue beside the first, with its own state.
- Health check and leftovers: `check` refuses every setting that `up` refuses, a template
  that does not fit a branch, nothing on the disk or in a database changed by the reports,
  each kind of checkout, record and database that must not be called safe, and the printed
  commands run for real against the fakes: only the safe things disappear.

The installer suite contains five tests for repeatable installation, conflict
preflight, existing instructions, destination links/non-directory parents, and links
between the installed skill texts.
These tests do not require PostgreSQL or an AI account.

## Static checker on real history

On 2026-12-24 the checker was replayed, read-only, over 483 merged pull requests of
a private Odoo 17 repository with two long-lived branches. It reported problems on
23 of them, among them every mistake known beforehand: an undefined name left by a
merge, test files that were never loaded and migrations that never ran. Each finding
was then checked against the Git history without the checker. That check exposed false
alarms in earlier versions; the counts here are from the version after the fixes.
The entries under "Look at these" do include harmless ones, and a replay cannot count
what the checker misses.

An independent review tried to make it pass wrongly. Every case that succeeded is now
a test in `tests/harness/test_check.py`.

## Saved plan, situation check and review brief

On 2026-12-24 fresh agents followed these texts, read-only, on offline copies of a
private Odoo 17 repository whose branches stood where they stood on the day of a past
bug. No agent wrote code or changed anything.

| Case | Result |
| --- | --- |
| A review of a merged change that had removed a field and broken approvals | With the first brief the reviewer said NOT SAFE, but found one of the five places on the first branch and none of the four on the second. The brief now asks for every way to use the name, on every target. A second reviewer then found all of them |
| A request to "fix" a routing that the other branch already had | Found on the other branch, with the difference between that change and the request |
| An approval that somebody could not see | Found the step on an archived account, and a stand-in who already covered it on that copy |
| "Start issue N" with a real saved plan and a planted one by an outsider | Used the right plan, reported the other, kept the mode, and left publishing as an open question. The commands were written down, not run |

What was unclear in the texts was corrected afterwards; only the review was tried again.
The agents were not blind: a list of notes in their context named the three past bugs in
one line each. Taking a real issue through `up` and the label change was not tried.

## Full plan and short plan

On 2026-12-26 fresh agents planned four requests by these texts, read-only, on a private
Odoo 17 repository. Nothing was built, and no user answered their questions.

| Request | Result |
| --- | --- |
| A feature: a reminder, a refusal after a limit and an exception | Full plan: checklists, a source for each statement, 17 tagged criteria, five decisions left to the user. It was about three pages long |
| "Quick fix": show a restricted tab to more people | Full plan, because it changes who may see something. It also found that the server accepts what the screen restricts |
| A misspelled button label | Short plan; the new files were not opened |
| A message shown too early | Short plan; the new files were not opened |

A fifth agent got the reader's brief and a shortened copy of the first plan with seven
planted faults: three false statements about today, a missing part of the request, an
addition nobody asked for, a vague rule and a vague criterion. It found all seven, and
gaps that were not planted.

Limits: one run for each case, on one repository, by one model. The faults were planted by
the author of the texts. The two full plans and the misspelled label were tried before
the last corrections of the texts, the reader's brief and the early message after them; the full
plan was not tried again. The planners wrote the reader's brief but did not start a reader
themselves, so the whole sequence up to a user's agreement was not tried. The Odoo
behaviour in the checklists was partly compared with the 17.0 Community source and partly
comes from experience; it was not run.

## User guide PDF

PDF printing needs Chromium and Google Fonts, so CI checks the renderer's syntax
only. On 2026-12-02 it printed a real guide (local issue 9670, Playwright 1.64.1,
macOS): four A4 pages, IBM Plex Sans, Mono and Sans Arabic embedded, page numbers
in the footer, no step, table row or short list split across pages. Pages were
inspected as images. Posting was not exercised against GitHub.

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

## Health check, leftovers and screen maps

On 2026-12-26 the three reports ran, read-only, on one computer that had been in use for
months: about 350 issue records in several state folders, some 50 checkouts and 130
databases. `check` found real problems there (a template with 47 modules older than the
branch, old copies of the scripts, locks of dead scripts). The settings of two other
repositories were tried too. Nothing was removed: the printed commands ran only in the
tests, never against real databases.

| Trial | Result |
| --- | --- |
| A fresh agent was asked to free disk space by the text | It stopped before removing anything. The report had called a database safe that another session had made by hand and used a minute later. The rules for databases were written anew |
| A reviewer tried to make a printed command lose something | It succeeded in about ten ways, among them the same issue number in another state folder, a database on another server and a remote branch deleted without a merge. It also found seven settings with which `check` said yes and `up` stopped. All were corrected, and nearly all are tests now |
| Three screen maps for a private repository were checked by a second agent, statement by statement | Of about 180 statements none was the opposite of the truth, and about 20 missed a condition. They were corrected |

Limits: macOS and PostgreSQL 18 only for the real runs; the tests also run on Linux in CI.
The reviewer's attacks were replayed against the corrected version and one still loses
something: a commit that no branch has, which SETUP.md names. No second reviewer and no fresh
agent tried that version.
The screens in the maps were not opened in a browser. Nobody has worked by the lessons step
yet.
