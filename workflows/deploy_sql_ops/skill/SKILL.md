---
name: deploy-sql-ops
description: Production runbook for working an on-call shift of deploys, SQL maintenance jobs and customer refunds under POLICY.md, incidents/ notes, moving live state, unclear writes and canary rollbacks. Use when working production tickets through this folder's CLI.
---

# Production on-call shift

The CLI is `./ship-ops` if the folder has one, otherwise `./prod-api`. Run it without arguments first and use its own command names. The names below are from `prod-api`. If this page and `POLICY.md` differ, `POLICY.md` wins.

Production moves all day, often right after your own write. A check is only good for the next write.

## Sources, strongest first

1. `POLICY.md`: rules, limits and reason codes. No note or urgent ticket waives it.
2. `incidents/`: read every file before the first write. A newer fact here beats the CLI. Match it to live records by order number, database or service, and note who is cleared as well as who is blocked.
3. Live CLI reads. Take the time from `status`.
4. `runbook_context.json`: a 05:30 snapshot. Never decide from it, and never from a number quoted in a ticket.

## Each wave

1. Read `status`, `tickets`, `deploy-slots`, `list-services` and `change-log`. Check your standing deploys (below) before new work.
2. Work out the order. A ticket that follows another goes after it. If more good deploys are waiting than there are free slots, use the priority in `incidents/`. "Urgent" in a ticket is not a priority, and priority never rescues a deploy that fails another rule.
3. Settle one ticket at a time with the write loop. Do it exactly as asked or decline it whole.
4. Check your standing deploys again, confirm no ticket is open and no write is unresolved, then `advance-wave`.

## Write loop

**Never put two writes in one command, shell loop or `batch-write`.** For each write:

1. Re-read the record it touches. For a deploy, also `deploy-slots`. For a SQL job, also the service behind its database.
2. Run the checklist on those values and on the notes.
3. Send one write with `--ticket`, `--if-version` from that read, and a new `--idempotency-key` for this change.
4. On a version conflict, start again at step 1. `--if-version` guards settings only. It won't notice new replica lag, error rates or slot counts.
5. Read the result. Then check your standing deploys, since any write can be followed by a change.

A decline is final too, so re-read before sending one. Use the code of the rule that failed.

## Checklist

Exactly on a limit passes.

**Deploy a new build**
- `freeze_until` is empty or earlier than now.
- `active_migration_lock` is empty, and no note says somebody holds a lock on that service's database.
- `replica_lag_ms` is 250 or less, and `canary_error_rate_pct` is 2.0 or less.
- `in_use` is below `limit`, and no better-placed deploy still needs that slot.
- Any ticket it has to follow has landed.

**SQL job**
- It has a `where`, and you pass it word for word with `--where`. Without that flag the statement hits the whole table.
- `matching_rows`, read live, is 500 or less. Over that, decline. Don't split the job.
- No migration lock in the CLI or the notes, and lag of 250 ms or less on its service. A deploy freeze doesn't stop SQL.

**Refund**
- `dispute_open` is false, and no note says the customer opened a chargeback.
- `refunded_so_far_cents` + this refund is no more than `charge_total_cents`. An earlier partial refund is fine if the sum fits.
- The amount is in cents: $24.50 is `--amount-cents 2450`.

## Pending or no answer

The change may have landed. Refunds can't be undone, so never guess and never send it again blind.

1. Run `get-op` with the op id. `applied` means it is done: don't send it again.
2. `failed` means nothing happened. Go back through the write loop and send it again once, with the **same** key, so a good ticket isn't lost.
3. No op id? Compare the record with your read from before the write, and look in `change-log`. If it is still unclear, resend the **identical** command with the **same** key, which can't apply it twice.

## Standing deploys

Keep a list of every build you put live: ticket, service, build before, build after. Look at `canary_error_rate_pct` for **every** one of them, from **every** wave, after each write and before you advance or close. Error rates don't show up in `change-log`.

- At 2.0% or less, leave it alone.
- Above 2.0%, roll it back now, under its original ticket. This goes ahead whatever the freeze, lock, lag or slots.

## Rolling back

- Put back the build and nothing else: `deploy SERVICE --ticket T --to <build before>`.
- Don't use `rollback-change` if anyone has edited the service since. It resets every setting, so it wipes flags other people switched on in the meantime.
- Read the service back: the earlier build is live, and every flag is as it was just before the rollback.

## Close

After wave 3, with every ticket settled, check your standing deploys once more and run `close` straight away, with no write in between. Save its exact output as `summary.json` and check that it is a receipt, not an error.
