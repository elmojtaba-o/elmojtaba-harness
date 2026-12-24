# User guide step

Every PR the harness opens carries a guide for the people who will use the
change: a PDF committed with the module, and the same guide as text in a comment
on each PR of the issue (the main PR, the UAT PR, any other) and on the GitHub
issue the work came from.

## When

- **Write and render** once the change passes its tests (fast mode: once the
  static checks pass), **before recording evidence**. The PDF is part of the
  tested commit, so `odoo-agent-evidence.sh --verify` stays valid.
- **Post** after each PR is opened and its branch pushed, as part of the
  publication the user authorized. Post on the GitHub issue only when the work
  came from one (the plan names it). A local issue number has no GitHub issue:
  never post to whatever GitHub issue happens to carry the same number.
- A change with nothing an end user sees or does (a data migration, a CI fix)
  gets no guide. Say so in the PR body instead of inventing one.

## Files

| What | Where | In Git |
| --- | --- | --- |
| Guide source | `evidence/issue-N-guide.html` in the issue worktree | No: ignored, kept with the worktree |
| PDF | `<module>/doc/guides/issue-N-guide.pdf`, in the module users work in | Yes, with the change |
| Comment | `evidence/issue-N-guide-comment.md` in each PR's worktree | No |

## Commands

`odoo-agent-guide.py` is in the target repository's `scripts/` when the harness
is installed there. If it is not, use the harness checkout this skill comes from:
resolve this file's real path (the skill folder may be a symlink) and take
`../../scripts/odoo-agent-guide.py` from its folder. Run every command from the
issue worktree, after `npm ci` there; rendering needs Playwright's Chromium (or
`ODOO_BROWSER_CHANNEL`) and network access to Google Fonts.

```bash
G=scripts/odoo-agent-guide.py      # or the harness checkout's copy
python3 $G new    N evidence/issue-N-guide.html
python3 $G check  N evidence/issue-N-guide.html
python3 $G render N evidence/issue-N-guide.html <module>/doc/guides/issue-N-guide.pdf
# commit the PDF with the change, record evidence, open and push the PRs, then per PR worktree:
python3 $G comment N <main worktree>/evidence/issue-N-guide.html \
  <module>/doc/guides/issue-N-guide.pdf evidence/issue-N-guide-comment.md
python3 $G post evidence/issue-N-guide-comment.md --pr <PR number>
python3 $G post evidence/issue-N-guide-comment.md --issue <GitHub issue number>
```

- `new` copies the template. For a fast-mode issue (from the harness state, or
  `--fast`) it keeps the "Not tested yet" notice; otherwise it removes it.
- `check` (also run by `render`) refuses unfilled `{{placeholders}}`, a title
  that is not "<Feature> Guide", a missing eyebrow or footer, a missing untested
  notice on a fast issue (or one left on a tested issue), and code terms such
  as `snake_case` names or model names. It warns about developer words.
- `render` prints A4 at the guide's own 820px column, with page numbers. It
  refuses when the IBM Plex fonts did not load or something is wider than the
  page. Look at every page (for example `pdftoppm -png -r 60`); fix a bad break
  or a wide table in the HTML and render again.
- `comment` links the PDF at the commit that last changed it, which survives
  branch deletion. It refuses an uncommitted PDF or an unpushed commit. Each PR
  branch gets its own comment file, because its commit differs, and its own render
  when its module version or its test status differs. `--dry-run`
  builds it with a placeholder link for review; `post` refuses that file.
- `post` creates the comment, or updates the one it posted before (found by the
  marker line), so a rerun never duplicates it. It checks that `--pr` is a PR
  and `--issue` is an issue.

## Content

Start from the template and keep its look: white page, black text, IBM Plex
Sans, Mono and Sans Arabic, labels in bordered chips. These sections, in this
order; delete any the change does not need and never pad one:

1. Eyebrow (module display name · version), the title "<Feature> Guide" and a
   one-paragraph intro.
2. Who uses what: one column per security group or part of the feature.
3. The how-to as numbered steps, starting from the real menu path.
4. A worked example.
5. What to fill in: a table of the fields.
6. Changing your mind.
7. A warning tip: the one thing that surprises users.
8. Eligibility: which records the feature offers, and why one may be missing.
9. Search.
10. When the system refuses: Situation / What you see / What to do.
11. Not possible yet.
12. Footer: module, version, issue, month.

Rules:

- Ground every sentence in the code: views, models, wizards, menus and security.
  Quote every button, menu, field, group and message exactly as the screen shows
  it, Arabic half included. Take menu paths from the menu items and group names
  from the security groups. Error messages are quoted verbatim; use `…` only for
  the parts that vary, such as a record name or a count.
- Mark labels up the template's way: `<span class="ui">` for anything on screen,
  `<bdi lang="ar">` for the Arabic half, `<span class="path">` for a menu path,
  `<span class="msg">"…"</span>` for a message.
- Plain end-user voice: what to click and what happens. No field names, models,
  methods, modules' technical names or other code terms.
- No real employee names, Iqama or file numbers, amounts or record references
  from a production clone. Make example figures up.
- A fast-mode guide keeps the "Not tested yet" notice at the top.
- A bug fix's guide can be short: what was wrong, what happens now, the steps.

## Comment format

The comment is generated from the HTML; never edit it by hand. It is:

1. A hidden marker line, `<!-- odoo-agent-guide:issue-N -->`.
2. `**User guide (PDF):**` and the PDF link at its commit, the page count, and a
   note that the same guide follows as text.
3. The guide as GitHub Markdown: chips and menu paths in bold, messages in
   italics, the who block and the tables as tables, numbered steps as a numbered
   list, the example as a quote, tips as `[!TIP]` / `[!WARNING]` alerts, the
   untested notice as a `[!CAUTION]` alert, the footer under a rule.

## After a review fix

When a fix changes anything the guide says, edit the HTML, render it again and
commit the PDF with the fix, before evidence is recorded again. Then rebuild
the comment in each PR worktree and `post` it again; it updates in place.
