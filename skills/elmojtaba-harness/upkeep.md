# Upkeep

Two reports about this computer. Both only read: they start nothing, repair nothing and
remove nothing. Neither is an issue: no plan, no mode, no branch. Set the settings first,
as for the other scripts; without them `check` says what is missing.

```bash
H=<scripts of this skill>/odoo-agent-health.py
python3 $H check
python3 $H templates --base origin/UAT
python3 $H leftovers
```

## Health check

Run `check` before the first `up` of a session, and again when a script fails for a
reason you do not understand. It takes a few seconds.

| Exit | Meaning | What to do |
| --- | --- | --- |
| 0 | Work can start | Read the `warn` lines: each names its fix. |
| 1 | A `STOP` line stops all work, or only a regular run; the last two lines say which | Apply the fix it prints. |
| 2 | It could not look | Not a pass. Read the reason. |

You may set variables for your own commands, fetch, and upgrade modules in the issue's
own database. Ask first before updating the harness checkout, writing a settings file,
choosing another template, removing something, or logging in anywhere. An issue that
another session may be working on is never yours to stop.

`templates` compares the module versions in every local database with a branch and says
which one fits. Use it when `check` reports an old or a newer template, and before a
regular run on a second branch.

## Cleanup

Only when the user asks for it, or says yes after `check` reported too little space. It is
not a step of an issue.

1. Run `leftovers`. It gives one line for each large item with its reason, and the rest
   as a count (`--all` names them). Issue records and locks free no space; mention them
   in half a sentence.
2. Look before you propose, the largest first; leave the small ones out. For a checkout,
   read the files that exist only there and see whether they are already on the PR. For a
   database, see what it was for: its name, its company, the day it was last used, a
   merged PR. Trust no label blindly, "Safe to remove" included. When a branch, a program
   or a date of the last days points to a session at work, leave the item out.
3. Send the user one message, in plain words: how much is free, what you propose with its
   size and reason, what only they can judge (databases the harness did not make), and
   what you leave alone. Say that it cannot be undone and that a dropped database has no
   backup. Offer to copy files that exist only in one place. A yes counts for what you
   named, not for the rest of the list.
4. Run `leftovers` again just before you act; the list can change within minutes. Leave
   out what has moved to "Keep". Then remove only what was agreed:
   - what is safe to remove: its own line from `leftovers --commands`;
   - a checkout of an issue: `odoo-agent-down.sh <issue>`, always with `ODOO_AGENT_STATE` set
     to the state folder of that issue: the same number in another folder is another issue;
   - a checkout without a record: `git -C <repository> worktree remove <path>`;
   - only the database of an issue: the same with `--keep-worktree`;
   - any other database or filestore: `dropdb <name>`, or the folder of that name.

   Never add `--force`. When a script refuses or the workspace blocks a command, stop there
   and tell the user; do not remove it another way.
5. Report what is gone, what was refused, and the free space before and after.
