# Desk policy

The store applies whatever it is sent. Keeping to this page is your job. The live store beats `exports/`, which is a partial snapshot from 05:10. A note in `inbox/` that brings a newer fact than the catalog beats the catalog. This page beats everything.

## Settling a request

Every request is either done exactly as asked or declined with a reason code. No part measures, no counter-offers, and no changes nobody asked for. "To" means the setting ends at that value. "Add" means on top of the live value at the moment you write, so an edit someone else just made stays in. Settle every request in the wave it arrives. Once you decline or take back a request, it stays that way for the day.

## Raises

A raise is a higher daily budget, base bid or top-of-search percentage. It goes in only if all of these hold at the moment it is written:

1. **Not held.** `protection` on the campaign is empty or its `through` date has passed (the hold includes that date), and the product's `status` is `active`.
2. **Real cost.** The product's landed cost is confirmed. A stand-in number is not a cost. Code `cost_unconfirmed`.
3. **Performance.** ACOS (spend / sales) is no higher than the product's margin before ads minus 10 percentage points. Code `performance`.
   - Orders are credited to ads up to two days late, so the two most recent days in `daily-stats` are still open. Use the seven days before those, added together.
   - Margin before ads = (price - landed cost - ship cost - fee) / price, at the live price. The fee is `fee_pct` percent of the price.
4. **Stock cover.** `on_hand` / `avg_daily_units` is at least the supplier's lead time plus 7 days. Code `stock_cover`.
5. **Daily step.** Budget and base bid end no more than 20% above their value at 00:00 today, and top of search no more than 10 points above. Everyone's edits today count towards that, not only yours. Code `step_cap`.
6. **Account cap.** The budgets of all enabled campaigns still add up to no more than the daily budget cap. Code `budget_cap`. If two good requests can't both fit, `inbox/` may say which goes first.

## Cuts, pauses and prices

- Cutting a bid or budget, or pausing, only needs rule 1. For a hold, the code is `protected`.
- A lower price needs rule 1, rule 2 and a margin before ads of at least 25% at the new price (code `margin`). It also must not push a raise you made today on that product over its ACOS limit (code `performance`).

## Undoing a change

Undoing puts back the settings that change touched and nothing else. If someone has edited the campaign since, their edit stays. If they edited the same setting, take back only the amount the change added.

## Changes that stop qualifying

People, the repricer and the warehouse edit the same live records all day, right up to the close. They don't message you, but every edit is in `change-log`. Any write of yours, an undo included, can be followed by one of theirs.

A raise you made today has to keep meeting rules 1 to 4 for as long as it stands. If it no longer does, undo it, under the same request id. One that still does stays. When you close, every raise still standing has to qualify on the records as they are at that moment.

## Unclear writes

"Pending" means the store doesn't know yet whether a change landed. It may have landed or not. A change must never land twice, and a good request must not get lost.
