# Reported revenue

Owner: Finance. Currency: USD.

Revenue for a month is every sale placed in that month, less every refund made in that month.

- The month runs midnight to midnight, Pacific time.
- A refund belongs to the month it was made in, whenever the order was placed.
- Sales count at the price the customer paid, before payment fees.
- Other currencies convert at the month-end rate. For November 2026: CAD 0.7085, EUR 1.1694, GBP 1.3459. Round each row to the cent.
- One payment is one sale. `payment_ref` identifies a payment.
- A manual journal entry counts only if `support_doc` names its supporting document.

## The exports

- `shop.csv` is the November report from the shop. Its total is the sum of `amount_usd`. Times are Pacific.
- `books.csv` is the November revenue ledger. Its total is the sum of `amount_usd`. Times are UTC.
- `order_id` is the shop's order number in both files.
