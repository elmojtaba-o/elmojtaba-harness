# Checklists by type of change

For a full plan only ([full-plan.md](full-plan.md)). Most requests are two or three types:
a new approval step is also access, messages and existing records. Read
[every change](#every-change) and the sections that fit, not the whole file.

These are points to settle, not questions to send. Look in the code, the issue and earlier
answers first. Ask only what is left **and** changes what people see, who may act, the
data or a criterion, a few at a time, each with a recommended answer. What is cheap to
undo becomes a numbered assumption. The Odoo behaviour named here was read in 17.0; for
another version check it in the source.

## Every change

- **Already there?** Search by label and by meaning, in standard Odoo, in the custom
  modules and on the other long-lived branch.
- **Who else uses it?** Other modules that extend the view, method or state; jobs, reports
  and filters that name it as text.
- **Later in its life:** edit, cancel, refuse, reset, return, copy, archive, delete.
- **Records that exist today:** old, in progress, locked, archived. How many?
- **Several at once:** a list selection, an import, a record created by other code.
- **Only on the server:** fields and views made in Studio, automation rules, saved filters,
  rights and templates changed by hand. The repository does not show them: ask.
- **Before first use:** groups, approvers, sequences, settings. Who sets them, and when?
- **Languages and phone**, where the users have them.

## Field

- **Settle:** who fills it and at which step; type, unit, exact choices; required from
  when; typed or calculated, and when it freezes; who sees and edits it, and until when;
  shown in list, search, group by, print, export; copied by Duplicate; logged in the chatter.
- **Look up:** a field that already means this; every place that creates the record.
- **Easily missed:** a default is written into every old record. A required or unique rule
  that old rows break is only logged and not applied. A stored calculated field runs over
  every old record. One that is not stored cannot be grouped, or searched without a search
  method. A field limited to a group fails for others in a filter or a sort order.

## New document or app

- **Settle:** what one record stands for and how many a month; its steps and who moves it;
  numbering and gaps; what happens when a linked record is cancelled or deleted; what it
  replaces, and whether history comes along.
- **Look up:** the standard app nearest to it, and why it is not enough.
- **Easily missed:** a model without access lines opens for nobody but the superuser. A new
  group is empty on the first day. Installing on an empty database and upgrading a full one
  are two cases.

## Approval or state

- **Settle:** what exactly waits; every arrow between states, who moves it and when; what
  if the approver is missing, archived, absent, the requester, or twice in the chain; one
  after another or together; where a refusal leads and whether it needs a reason; what may
  be edited after submitting, and whether that starts again.
- **Look up:** the state field and what other modules add to it; overrides of the action
  methods; state names used as text in filters, reports, jobs and record rules; a second
  screen for the same approval.
- **Easily missed:** documents in progress on release day have nobody for the new step. A
  hidden button can still be called, so the server must refuse. Documents in a new state
  drop out of existing filters and reports. Double click. Links copied to duplicates.

## Access or visibility

- **Settle:** a table of roles by see, create, edit, delete, approve, print, export; own,
  team, department, company or all; who loses something today, and who agreed; who is in a
  new group on the first day.
- **Look up:** groups and what they imply, access lines, record rules, `groups=` on fields
  and views, `sudo()`, controllers.
- **Easily missed:** rights add up, so taking a right from one group does nothing while
  another gives it. Group rules widen each other; only a rule without a group narrows for
  all. Rules marked `noupdate` do not change with the code. Taking an implied group away
  in code can leave it with the users who have it. The value still shows in a report, an
  export, the chatter or a linked record. An administrator is not a valid tester.

## Form, list or print layout

- **Settle:** which screen, for which role, in which state; exact labels; a picture or a
  sample; also the list, the phone, the print?
- **Look up:** every view that extends it, with priority and `replace`; a second form for
  the same document.
- **Easily missed:** another module replaces the area and hides the change. The other
  users of the shared form. Long names, empty values, right to left.

## Report

- **Settle:** who decides what with it; what one line is; which date, states and companies
  count; credit notes and returns; currency and tax; the existing report it must match,
  and for which period; one example with the expected figures.
- **Look up:** how that other report is calculated, and whether it was changed too.
- **Easily missed:** the reader may lack rights on the source records, or see a cost or
  salary they should not. Currencies added together. The empty result. The total equals
  the lines. Numbers stay numbers in Excel. Speed on real volume.

## Accounting or stock

- **Settle:** one worked example line by line: account, debit, credit, partner, analytic,
  journal, date, draft or posted; tax, currency, rounding, advance; what cancel, return
  and credit note do; partial quantity and backorder; who in finance agreed.
- **Look up:** overrides of posting, reset, cancel, reversal and validation; lock dates;
  valuation of the product categories.
- **Easily missed:** a date in a locked period moves. Reset to draft removes analytic lines
  and reconciliation. A done transfer can only be returned. Backorders and reversals are
  copies, so copied links come along. The exact full amount, and a second click.

## Job, message or automation

- **Settle:** what starts it and in which time zone; which records match, and how many on
  the first run; who receives it, and what if nobody can; exact subject and text; what
  stops it; who hears of a failure.
- **Look up:** existing jobs, automation rules, templates and followers for the document.
- **Easily missed:** the first run floods people about old records. A failed job is rolled
  back and only logged. Assigning an activity already notifies. Templates marked
  `noupdate` do not change with the code. Two runs, one message. One bad record must not
  stop the rest.

## Integration

- **Settle:** which system is right, field by field; direction and how often; the key that
  matches records; what an unknown key, a repeated message or an outage does; whether a
  correction by hand may be overwritten; from which date; who holds the credentials.
- **Look up:** routes, outgoing requests, system parameters, jobs, neutralization scripts.
- **Easily missed:** Odoo repeats a request when the database reports a conflict, so a call
  inside it can go out twice. A test copy may still call the live system. No credentials in
  the plan. A log and an off switch.

## Data correction or import

- **Settle:** the exact rule that picks the records, and the count today; from which value
  to which; posted, locked or archived ones included; who approved it; how it is undone.
- **Look up:** checks and side effects of create and write; what is calculated from it.
- **Easily missed:** a second run changes nothing. Count and total before and after.
  Messages and chatter during the run. In an import: a blank cell clears the value, no
  external id makes duplicates, day and month swap.

## Removal or rename

- **Settle:** only the label, or the technical name; what replaces it; what happens to the
  data; who still uses it.
- **Look up:** the whole word on every long-lived branch: Python, search domains, XML,
  JavaScript, reports, tests. Then ask about saved filters, exports and Studio.
- **Easily missed:** the upgrade drops the column of a removed field with its data, and a
  rename is a removal plus an empty field unless a script moves it first. Old records can
  hold a removed state. Old documents must still print.
