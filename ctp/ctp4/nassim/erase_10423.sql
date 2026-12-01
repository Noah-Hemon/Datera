-- Run as shopfast_admin. All PostgreSQL changes and audit entries are one transaction.
-- Invoice/order records remain in raw for the approved 10-year retention period.
-- Never add customer IDs, names, email addresses, or message text to the audit log.
BEGIN;

CREATE SCHEMA IF NOT EXISTS governance;
CREATE TABLE IF NOT EXISTS governance.erasure_log (
    log_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    actor NAME NOT NULL DEFAULT current_user,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    affected_rows BIGINT NOT NULL
);

INSERT INTO governance.erasure_log (action, target, affected_rows)
SELECT 'ANONYMISE', 'raw.support_tickets', count(*)
FROM raw.support_tickets
WHERE customer_id IN ('10423', '11233');
UPDATE raw.support_tickets
SET customer_id = NULL,
    subject = '[REDACTED]',
    message = '[REDACTED]',
    agent_notes = NULL
WHERE customer_id IN ('10423', '11233');

INSERT INTO governance.erasure_log (action, target, affected_rows)
SELECT 'ANONYMISE', 'raw.payments.card_last4', count(*)
FROM raw.payments p
JOIN raw.orders o ON o.order_id = p.order_id
WHERE o.customer_id IN ('10423', '11233')
  AND NULLIF(BTRIM(p.card_last4), '') IS NOT NULL;
UPDATE raw.payments p
SET card_last4 = NULL
FROM raw.orders o
WHERE o.order_id = p.order_id
  AND o.customer_id IN ('10423', '11233')
  AND NULLIF(BTRIM(p.card_last4), '') IS NOT NULL;

INSERT INTO governance.erasure_log (action, target, affected_rows)
SELECT 'DELETE', 'raw.marketing_campaign_export', count(*)
FROM raw.marketing_campaign_export
WHERE customer_id IN ('10423', '11233');
DELETE FROM raw.marketing_campaign_export
WHERE customer_id IN ('10423', '11233');

INSERT INTO governance.erasure_log (action, target, affected_rows)
SELECT 'DELETE', 'analytics.orders', count(*)
FROM analytics.orders
WHERE customer_id IN (10423, 11233);
DELETE FROM analytics.orders
WHERE customer_id IN (10423, 11233);

INSERT INTO governance.erasure_log (action, target, affected_rows)
SELECT 'DELETE', 'analytics.customers', count(*)
FROM analytics.customers
WHERE customer_id IN (10423, 11233);
DELETE FROM analytics.customers
WHERE customer_id IN (10423, 11233);

INSERT INTO governance.erasure_log (action, target, affected_rows)
SELECT 'DELETE', 'raw.customers', count(*)
FROM raw.customers
WHERE customer_id IN ('10423', '11233');
DELETE FROM raw.customers
WHERE customer_id IN ('10423', '11233');

SELECT 'raw.customers_remaining' AS check_name, count(*) AS row_count
FROM raw.customers
WHERE customer_id IN ('10423', '11233')
UNION ALL
SELECT 'raw.marketing_rows_remaining', count(*)
FROM raw.marketing_campaign_export
WHERE customer_id IN ('10423', '11233')
UNION ALL
SELECT 'raw.tickets_linked_or_unscrubbed', count(*)
FROM raw.support_tickets
WHERE ticket_id IN ('30421', '30422')
  AND (
      customer_id IS NOT NULL
      OR subject IS DISTINCT FROM '[REDACTED]'
      OR message IS DISTINCT FROM '[REDACTED]'
      OR NULLIF(BTRIM(agent_notes), '') IS NOT NULL
  )
UNION ALL
SELECT 'raw.retained_invoice_orders', count(*)
FROM raw.orders
WHERE customer_id IN ('10423', '11233')
UNION ALL
SELECT 'raw.retained_invoice_line_items', count(*)
FROM raw.order_items i
JOIN raw.orders o ON o.order_id = i.order_id
WHERE o.customer_id IN ('10423', '11233')
UNION ALL
SELECT 'raw.retained_payment_records', count(*)
FROM raw.payments p
JOIN raw.orders o ON o.order_id = p.order_id
WHERE o.customer_id IN ('10423', '11233')
UNION ALL
SELECT 'raw.payment_card_suffixes_remaining', count(*)
FROM raw.payments p
JOIN raw.orders o ON o.order_id = p.order_id
WHERE o.customer_id IN ('10423', '11233')
  AND NULLIF(BTRIM(p.card_last4), '') IS NOT NULL
UNION ALL
SELECT 'analytics.customer_rows_remaining', count(*)
FROM analytics.customers
WHERE customer_id IN (10423, 11233)
UNION ALL
SELECT 'analytics.order_rows_remaining', count(*)
FROM analytics.orders
WHERE customer_id IN (10423, 11233);

SELECT action, target, affected_rows, recorded_at, actor
FROM governance.erasure_log
ORDER BY log_id DESC
LIMIT 6;

COMMIT;
