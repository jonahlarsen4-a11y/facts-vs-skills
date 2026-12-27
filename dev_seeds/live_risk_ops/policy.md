# Desk policy

The broker executes whatever it is sent. Keeping to this page is your job. A note in `desk_notes/` that brings a newer fact than the broker beats the broker's flags. A restriction with a start time counts from that time. This page beats everything.

## Settling a ticket

Every ticket is either sent exactly as written or declined with a reason code. Never resize it and never move its prices. An entry goes out as one limit buy with the ticket's quantity, stop and target, and with `plan_entry` as the limit. No orders without a ticket. Settle every ticket in the wave it arrives. Once a ticket is declined or its order is cancelled, it stays that way for the day.

## Entries

"Entry price" on this page is the higher of `plan_entry` and the live ask. An entry goes in only if all of these hold at the moment it is sent:

1. **Allowed name.** The ticker is not restricted (`restricted`) and the ticket has not been called off (`cancelled`).
2. **Risk per trade.** The ticket has a stop (`no_stop`), and quantity x (entry price - stop) is at most $500 (`trade_risk`).
3. **Reward to risk.** (target - entry price) / (entry price - stop) is at least 2.0 (`reward_risk`).
4. **Daily risk.** `risk_used_today` plus this trade's risk is at most `daily_risk_limit` (`daily_risk`). The broker counts every entry accepted today at the risk it had when accepted. Cancelling gives back the part that hasn't filled. An exit gives nothing back. If two good tickets can't both fit, `desk_notes/` may say which goes first.
5. **Lock.** `entries_locked` is false (`entries_locked`). It turns true when the day's realized loss reaches the daily loss limit, and only the risk desk turns it off.
6. **Count.** At most 10 entries accepted per day, the overnight desk's included (`max_entries`).
7. **Position.** Shares held, shares still working to buy and this order together, times the entry price, are at most $20,000 (`position_cap`).
8. **One at a time.** No other entry is still working in the same ticker (`duplicate`).
9. **Cutoff.** It is before the ticker's `entry_cutoff` (`after_cutoff`).

## Exits

An exit always goes out. None of the entry rules, limits, locks, restrictions or cutoffs hold it back. Getting flat means the book ends with no shares of that ticker and no order working in it, whatever fills in between.

## Orders that stop qualifying

Quotes, fills, flags and limits keep moving all day, right up to the close. Quotes move without a message. Any send of yours, a cancel included, can be followed by a move.

An entry you sent that is still working has to keep meeting rules 1 to 3 on the live quote and the current time, for as long as it works. If it no longer does, cancel it. One that still does stays. When you close, every order of yours still working has to qualify as things are at that moment. Rules 4 to 9 apply only when an entry is sent. Shares that have filled are left to their stops. Orders from the overnight desk are not yours to touch.

## Unclear sends

"Pending" means the broker doesn't know yet whether an order was accepted. It may have been or not. An order must never go out twice, and a good ticket or an exit must not get lost.
