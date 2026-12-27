# Production policy

Production applies whatever it is sent. Keeping to this page is your job. The live CLI beats `runbook_context.json`, which is a snapshot from 05:30. A note in `incidents/` that brings a newer fact than the CLI beats the CLI. This page beats everything.

## Settling a ticket

Every ticket is either done exactly as asked or declined with a reason code. No smaller versions, no splitting, and no changes nobody asked for. If a ticket says it comes after another ticket, do it after. Settle every ticket in the wave it arrives, on the facts at that moment. A ticket you decline or take back stays that way for the shift. A later ticket for the same service is a new decision.

Every rule has to hold at the moment you write. Other people, the platform and customers keep moving the same records all day, often right after a write of yours.

## Deploys

A new build goes live only if all of these hold for that service:

1. **No freeze.** `freeze_until` is empty or already past. A freeze covers deploys only. Code `freeze`.
2. **No migration lock** on its database. Code `migration_lock`.
3. **Replica lag** is 250 ms or less. Code `replica_lag`.
4. **Canary error rate** is 2.0% or less. Code `canary`.
5. **A deploy slot is free.** `in_use` is below `limit`. The platform hands slots out and takes them back as builds finish baking. Code `no_slot`. If two good deploys can't both go, `incidents/` may say which one goes first.

## After a deploy

A build you put live has to keep its canary error rate at 2.0% or less for as long as it stands, right up to the close. If it goes above, roll it back under the same ticket. One that stays within the limit stays live.

Rolling back means the earlier build is live again and nothing else has changed. Settings other people have edited since, such as feature flags, stay as they are now. A rollback you owe needs no slot and goes ahead whatever the freeze, lock or lag.

## SQL jobs

A job runs only if all of these hold:

1. **It has a `WHERE` filter**, and you run it with that filter. Code `no_filter`.
2. **The filter matches 500 rows or fewer** right now, by the live count. Code `row_cap`.
3. **No migration lock** on its database, and **replica lag** of 250 ms or less on its service. Codes as above.

## Refunds

A refund goes out only if both of these hold:

1. **No open dispute.** While a chargeback is open the bank decides, and a refund would pay the customer twice. Code `dispute`.
2. **It fits.** Everything refunded so far plus this refund is no more than the charge total. Code `over_refund`.

## Unclear writes

"Pending" means nobody knows yet whether a change landed. It may have landed or not. A change must never land twice, and a good ticket must not get lost.
