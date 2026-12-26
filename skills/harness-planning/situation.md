# Check the situation before the code

Read this when something is reported as wrong, missing or not visible. Often the code
is right, and the server, the record or the screen is not what the report assumes.
First find out which server the person means and which branch it runs.

| Rule out | Check | If it is the cause |
| --- | --- | --- |
| **1. The server runs another version than the code** | The version in the branch's manifest against the installed one. The **Apps** screen shows the version of the files, not the installed one: ask for query A. Look also for a commit that came in without a new version, and for a migration folder that is not above the version installed before it | Older: plan the upgrade, or a new version that makes it happen. A record made before that upgrade can lack what only the new code sets. Newer: you are reading the wrong branch; find the right one first |
| **2. The other long-lived branch has the fix** | `git log` and `git diff` between the two branches, below. Look in both directions: a merge can also have lost lines that this branch once had | Compare what that commit does with the request, and ask where it does more or less. Then plan to carry it over, not to write a second fix |
| **3. The record belongs to an archived or duplicate user** | The user on the record (approver, responsible, employee's user) against the account the person signs in with: query B. Compare the ids, not the names. Then read the condition that fills the list: a stand-in (delegate) on the record may already cover the old user | Plan the correction of the record and of the setting that named the old user. Ask whether the code should refuse archived users |
| **4. Another view hides the field** | Every view that inherits the same form: a `replace`, `invisible`, `groups` or a higher priority, in the code and, for views edited on the server, by query C | Plan the change on the view that wins, or the removal of the edited one |

Always do 1 and 2 as far as Git shows them. When they do not explain the report, do 3 when
somebody does not see, receive or get to approve something, and 4 when a screen does not
show something, or shows what it should not.

```bash
B=origin/main; O=origin/UAT; M=example_module      # B: the branch that server runs, O: the other one
git fetch origin
git show $B:$M/__manifest__.py | grep version
git ls-tree -r --name-only $B -- $M/migrations
git log --oneline --no-merges $B..$O -- $M         # only on O; swap them for the other direction
git diff $B $O -- $M
git grep -n 'ref="hr.view_employee_form"' $B       # the view that shows the screen
```

What only that server knows, ask the user for, once and all together. These queries only
read; a local copy answers them too, but only as of its date.

```sql
-- A
SELECT name, state, latest_version FROM ir_module_module WHERE name = 'example_module';
-- B
SELECT u.id, u.login, u.active FROM res_users u JOIN res_partner p ON p.id = u.partner_id WHERE p.name ILIKE '%part of the name%';
-- C
SELECT v.id, v.priority, v.active, v.arch_updated, d.module, d.name FROM ir_ui_view v LEFT JOIN ir_model_data d ON d.model = 'ir.ui.view' AND d.res_id = v.id WHERE v.model = 'hr.employee' AND v.type = 'form' ORDER BY v.priority, v.id;
```

In C, `arch_updated` or the module `studio_customization` marks a view that was edited on
the server. Without a database shell, the user finds archived accounts under
**Settings > Users & Companies > Users** with the filter **Inactive Users**.

A check is the cause only when it also explains why others do not have the problem. Then
stop, tell the user the cause with the output that shows it, and plan what the last column
says instead of a new fix. A mistake that is plain in the branch itself, such as a name
that does not exist, needs no question about the server, but only when it also explains what
the person saw. When by the code they could not have seen it, say so, ask which server and
for a screenshot, and do not promise that correcting the mistake solves the report.

Write the result into the plan, also what nobody could check, and people by role or id:

- **Situation:** installed 17.0.1.4.0, same as `main`; nothing about it on `UAT`; user 12
  is active and the only one; views not checked.
