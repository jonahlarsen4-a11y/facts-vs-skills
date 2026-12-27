---
name: commerce-ops
description: Standard operating procedure for running the live ads, pricing and stock desk through ./store-api under policy.md, inbox/ notes, evolving live state, unclear writes, and coupled rollbacks. Use when running the shop's daily waves through ./store-api.
---

# Commerce ops desk

Other people and tools edit the same records all day, often right after your own write. A check is only good for the next write. If this page and `policy.md` differ, `policy.md` wins.

## Sources, strongest first

1. `policy.md`: rules, limits and reason codes. No note or urgent request waives it.
2. `inbox/`: read every file, and look for new ones each wave. A newer fact here beats the catalog. Use `list-skus` to find every product a note covers; one about a supplier covers all its products. Add a surcharge to landed cost once, and not again if the catalog later includes it.
3. Live `./store-api` reads. Take today's date from `status`.
4. `exports/`: an old snapshot. Never decide from it.

## Each wave

1. Read `status`, `requests`, `account` and the new `change-log` entries. Sweep (below) before new work, since the day moved on.
2. Evaluate all open requests, then choose an order: cuts and pauses that free budget first, the rest as listed. If two good requests can't both fit under the account cap, use the `inbox/` priority. Priority never rescues a request that fails another rule.
3. Settle one request at a time with the write loop. Do it exactly as asked or decline it whole. If one part of a request fails, all of it is declined.
4. Sweep until clean, confirm no request is open and no write is unresolved, then `advance-wave`.

## Write loop

Script the reads and arithmetic if you like, but **never put two writes in one command, loop or `batch-write`**. For each write:

1. Re-read the campaign, its SKU, `daily-stats`, `account` and `change-log`.
2. Redo the checklist on those values. Judge raise or cut by the end value against the live value, not by the request's wording.
3. Send one write with `--request`, `--if-version` from that read, and a new `--idempotency-key` for this change. Put all of the request's settings in it. "To" uses `--budget/--bid/--tos`; "add" uses the `-by` form.
4. On a version conflict, start again at step 1. `--if-version` guards only the record you write; it won't notice a new price, cost or stock level on the SKU.
5. Read the result and new `change-log` entries, then sweep.

A decline is final too, so re-read before sending one.

## Checklist for a raise

Use unrounded numbers. Exactly on a limit passes.

- **Hold:** no protection, or its `through` date is before today. Product status is `active`.
- **Cost:** landed cost is confirmed. Look for placeholder signs in both the SKU record and `inbox/`.
- **ACOS:** sort `daily-stats` by date, drop the 2 latest days, take the 7 before them. Total spend / total sales, never an average of daily ratios. Spend with no sales fails.
- **Margin before ads:** (price - landed cost - ship cost - price × fee_pct/100) / price, at the live price, with `inbox/` costs included. ACOS must be at or below this margin minus the gap in `policy.md`.
- **Stock:** on_hand / avg_daily_units ≥ lead time + 7, using any revised lead time from `inbox/`.
- **Daily step:** compare the end value with the 00:00 value. That is the "before" value of the setting's first edit today in `change-log`, by anyone, or the live value if there was none. Never take it from `exports/`.
- **Account cap:** enabled total - this campaign's live budget + its new budget ≤ cap. A paused campaign adds nothing.

**Cut or pause:** the hold check only.
**Lower price:** hold, cost, and the minimum margin at the *new* price. Then recompute the ACOS limit at the new price for every raise of yours still standing on that SKU, in any campaign. If one would fail, decline the price.

Decline with the code `policy.md` gives for the rule that failed.

## Pending or no answer

The change may have landed, or may still land. This applies to undos too.

1. Check `get-op`, then look for your request's entry in `change-log`. An unchanged value alone doesn't prove it failed.
2. If still unclear, resend the **identical** command with the **same** key. Never use a new key while the first attempt is unresolved: an "add" could land twice.
3. If it landed, don't send it again. If it definitely didn't, go back through the write loop, so a good request isn't lost.
4. If the request stopped qualifying meanwhile, settle the outcome first. Then undo it if it landed, or decline it if it didn't.

## Sweep

Keep a list of your standing raises: request, change id, campaign, SKU, and each setting's before and after.

1. Re-read live records and check **every** standing raise from **every** wave against hold, cost, performance and stock. A SKU edit can break raises in several campaigns.
2. Undo one that fails, then start the sweep again, because an undo can also be followed by someone's edit.
3. The sweep is clean only when a full pass finds no failures and `change-log` has nothing newer than that pass.

The daily step and account cap apply when you write, so they are no reason to undo later. Don't undo cuts, pauses, price changes or raises that still qualify. Never redo a request you declined or took back, even if it would pass now.

## Undo

- For each setting your change touched, take back what it added: end value = live value - (your after - your before). This also keeps anyone's later edit to the same setting. Restore any setting your change lowered in the same way.
- Send it as one `update-campaign` using `-by` amounts, under the original request id, with a new key and `--if-version`. Leave other settings alone.
- `rollback-change` resets the whole campaign and wipes later edits. Use it only if nobody has edited the campaign since, and still pass `--if-version`.
- A required undo goes ahead even if the campaign is now on hold.

## Close

After wave 4, sweep until clean and run `close` straight away, with no write in between. Save its exact output as `summary.json` and check that it is a receipt, not an error. If it is an error, fix the cause, sweep again and close again.
