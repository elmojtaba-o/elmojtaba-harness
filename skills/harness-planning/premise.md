# Attack the premise

Read this when the same thing has failed twice or more: a bug that came back
after two fixes, a plan that was sent back twice on the same point, or two
proposals turned down for the same reason. After one failure, plan as usual.

> When two or more fixes that share one premise have failed the same gate, suspect the premise, not the fixes.
>
> - Write the premise down: the one sentence every failed fix assumed.
> - Test it before the next fix. Find an observation that would come out differently if the premise were false, and make it. Look at how the failures are distributed, not only at how large they are.
> - If the evidence contradicts the premise, look for what the failures share that it did not predict. If one part always lands on the losing side, change what puts it there instead of adding a mechanism that cleans up after it.
>
> Do not start the next fix before the premise is written down and tested.

The quoted text is the skill `principle-attack-the-premise` from
[pstack-claude](https://github.com/michael-denyer/pstack-claude), under its
[MIT license](premise-LICENSE.txt). The rest applies it to planning, where you
test by reading and asking. Planning never starts a runtime.

## Steps

1. **Collect the failures.** Find the earlier fixes, plans and refusals in the
   closed issues, the merged PRs and the module's history. Read what each changed.
2. **Make sure they failed.** A fix that is only on another branch, was lost in a
   merge, or whose module was not upgraded on that server has not failed. Then
   plan its delivery, not another fix. Ask which version is installed there.
3. **Write the premise** in one sentence that can be wrong: "The date is wrong
   because the print converts the time zone."
4. **Find the observation.** Write what you would see if the premise is true, and
   what if it is false. When both are the same, it is no test. Compare the
   records, roles, companies, branches or entry paths that show the problem with
   those that do not.
5. **Make the observation** in the code and its history. For what only the screen
   or the data shows, ask the user to look at two named records.

| Result | Then |
| --- | --- |
| It speaks against the premise | Say so plainly, also when the premise was the user's or yours. Plan the cause that the failed cases share |
| It fits the premise | Say why the earlier fixes failed all the same, for example a second place with the same mistake, and plan that part |
| Reading and asking cannot test it | Plan an investigation whose criteria are the two possible results, and say whether it needs a regular run. Do not plan another fix on the same guess |

## In the plan

```markdown
- **Premise of the earlier fixes:** the print converts the time zone wrongly (two merged fixes, <links>).
- **Tested by:** comparing requests that a stand-in approved with requests that the manager approved. If the time zone were the cause, both would be wrong.
- **Result:** false. Only requests approved by a stand-in are wrong, because that path writes the date again (`<path:line>`).
```

Add one acceptance criterion for the case that contradicted the premise, and one
for the cases that were right all along and must stay so. If an earlier fix is no
longer needed, ask whether it should go.
