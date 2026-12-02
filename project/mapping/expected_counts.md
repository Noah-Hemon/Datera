# Expected counts

What the lifecycle job should find in the ShopFast data at three dates: today (2026-12-01), +2 years and +3 years. The dry-run of the job should give the same numbers. No legal hold is taken into account here.

How we count:
- last activity of a customer = latest of signup date, last order and last ticket
- a row is expired if `clock + period < as_of` (strict, like in CONTRACT.md)
- customer deleted 3 years after last activity; its orders are then archived early, its tickets and marketing rows deleted
- order archived 3 years after 31 Dec of its year
- card_last4 emptied 13 months after the payment (only payments that still have one)
- ticket deleted 3 years after created_at
- customers and orders are counted by id (some ids are duplicated in raw)

| as_of | customers to delete | with orders | orders to archive (3 years) | orders archived early | card_last4 to empty | tickets to delete | marketing rows to delete | orders without date |
|---|---|---|---|---|---|---|---|---|
| 2026-12-01 (today) | 7 | 0 | 0 | 0 | 1302 | 0 | 4 | 11 |
| 2028-12-01 (+2 years) | 102 | 90 | 0 | 207 | 2949 | 0 | 51 | 11 |
| 2029-12-01 (+3 years) | 1228 | 1213 | 2732 | 2435 | 2949 | 422 | 596 | 11 |

Measured on a fresh database (`docker compose down -v` then `up -d`: raw = the CSV files, nothing deleted yet).

What it shows:
- today there is already a backlog: 7 customers and 1302 card numbers kept too long
- at +2 years no order is old enough yet (2025 orders expire on 31 Dec 2028), but 207 are archived early because their customer is deleted
- at +3 years almost everything goes, except customers still active end of 2026 / in 2027, orders of 2026 whose customer is still active or unknown, and the 11 orders without date

## How we got these numbers

Read-only query on the ShopFast database (`raw` schema), signup dates read with the separator rule from `date_quality_findings.md`:

```sql
WITH as_of(d) AS (VALUES (date '2026-12-01'), (date '2028-12-01'), (date '2029-12-01')),
signup AS (
  SELECT trim(customer_id) AS customer_id,
         max(CASE WHEN s ~ '^\d{4}-\d{2}-\d{2}$' THEN to_date(s, 'YYYY-MM-DD')
                  WHEN s ~ '^\d{4}/\d{2}/\d{2}$' THEN to_date(s, 'YYYY/MM/DD')
                  WHEN s ~ '^\d{2}/\d{2}/\d{4}$' THEN to_date(s, 'DD/MM/YYYY')
                  WHEN s ~ '^\d{2}-\d{2}-\d{4}$' THEN to_date(s, 'MM-DD-YYYY') END) AS signup_d
  FROM (SELECT customer_id, trim(signup_date) AS s FROM raw.customers) c
  GROUP BY 1),
orders AS (
  SELECT trim(order_id) AS order_id, max(trim(customer_id)) AS customer_id,
         max(nullif(trim(order_date), '')::date) AS order_d
  FROM raw.orders GROUP BY 1),
tickets AS (
  SELECT trim(customer_id) AS customer_id, left(created_at, 10)::date AS ticket_d
  FROM raw.support_tickets),
last_activity AS (
  SELECT s.customer_id,
         greatest(s.signup_d,
                  (SELECT max(order_d)  FROM orders  o WHERE o.customer_id = s.customer_id),
                  (SELECT max(ticket_d) FROM tickets t WHERE t.customer_id = s.customer_id)) AS last_d
  FROM signup s),
deleted AS (
  SELECT a.d, l.customer_id FROM as_of a JOIN last_activity l ON l.last_d + interval '3 years' < a.d)
SELECT a.d AS as_of,
  (SELECT count(*) FROM deleted x WHERE x.d = a.d) AS customers_to_delete,
  (SELECT count(*) FROM deleted x WHERE x.d = a.d
      AND x.customer_id IN (SELECT customer_id FROM orders)) AS with_orders,
  (SELECT count(*) FROM orders o
    WHERE make_date(extract(year FROM o.order_d)::int, 12, 31) + interval '3 years' < a.d) AS orders_to_archive,
  (SELECT count(*) FROM orders o
    WHERE NOT (make_date(extract(year FROM o.order_d)::int, 12, 31) + interval '3 years' < a.d)
      AND o.customer_id IN (SELECT customer_id FROM deleted x WHERE x.d = a.d)) AS orders_archived_early,
  (SELECT count(*) FROM raw.payments p
    WHERE trim(coalesce(p.card_last4, '')) <> ''
      AND p.payment_date::date + interval '13 months' < a.d) AS card_last4_to_empty,
  (SELECT count(*) FROM tickets t
    WHERE t.ticket_d + interval '3 years' < a.d
       OR t.customer_id IN (SELECT customer_id FROM deleted x WHERE x.d = a.d)) AS tickets_to_delete,
  (SELECT count(*) FROM raw.marketing_campaign_export m
    WHERE trim(m.customer_id) IN (SELECT customer_id FROM deleted x WHERE x.d = a.d)) AS marketing_to_delete,
  (SELECT count(*) FROM orders o WHERE o.order_d IS NULL) AS orders_without_date
FROM as_of a ORDER BY a.d;
```
