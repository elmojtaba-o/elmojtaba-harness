# Lessons and screen maps

## At the end of a task

When the work is ready, before the last commit of the branch, ask one question: what went wrong or cost time that the
next agent would meet again? Usually nothing. Then write nothing and say nothing.

Otherwise write it once, in the first place that fits:

| The lesson | Where it goes |
| --- | --- |
| How to reach, test or understand a screen, or a trap of one module | The module's [screen map](#screen-map), in the PR of this task |
| A mistake that reading the files could have caught | A proposal for `odoo-agent-check.py`, with the example that it missed |
| A rule that would hold in every project | A proposal for the text of the harness |
| A setting of this computer, or how this user likes to work | Your own memory, if you have one |

- It happened in this task and you saw it. A guess is not a lesson.
- One or two sentences: what you see, why, what to do. Correct or remove the statement it
  replaces instead of adding a second one.
- A proposal is one line in your report. Change the harness or the repository's
  instructions only after the user says yes to it.

## Screen map

One short file for each app, `<module>/doc/screen_map.md`, so that nobody has to find the
same screens again. Read it before you look for a screen, plan a test or explain a report
of a user. It is a shortcut, not proof: check in the code what your change depends on.

Write a new one when the user asks for it, or when a task made you work out most of it
anyway. Never for a small fix alone. When your change makes a statement wrong, correct it
in the same commit; on a second branch, check it against that branch.

```markdown
# Screen map: <app>
Checked against <branch> <commit> on <date>, by <reading the code | opening the screens>.

## Screens
| Screen (words people use) | Menu path | Model, form view id | Who sees it |

## Names people mix up
What a request says, and the record it means.

## Test it
What must be configured, which user and groups, the shortest path to the interesting
state with the exact button labels, the tests that exist and those that fail for a known
reason.

## What usually goes wrong
| What you see | Why | What to do |

## Before you change it
Only what the code does not show at first sight: the method to use, the places that must
change together.
```

- Copy labels, menu names, groups and external ids exactly. Leave out what you could not
  confirm.
- At most about 90 lines. It does not repeat the user manual.
- No names of people, amounts, document numbers or passwords.
- Say when a statement holds on one branch only.
- Look at the menus and rules in a copy of the real database too: a customisation made
  there is not in the code.
