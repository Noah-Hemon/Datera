-- CTP 4 - Erasure of request DSAR-2026-014 (customer accounts found in runbook section 1)

--   Get-Content erase_10423.sql | docker exec -i shopfast-db psql -v ON_ERROR_STOP=1 -U shopfast_admin -d shopfast


\set ON_ERROR_STOP on
BEGIN;

-- 0. Infrastructure (idempotent) -----------------------------------------------------------------
CREATE EXTENSION IF NOT EXISTS pgcrypto;                       -- hmac() for the suppression list

CREATE SCHEMA IF NOT EXISTS governance;
REVOKE ALL ON SCHEMA governance FROM PUBLIC;
CREATE TABLE IF NOT EXISTS governance.erasure_log (
    log_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id    text        NOT NULL,                        -- e.g. DSAR-2026-014: the link to the person lives in the DPO's DSAR file
    step          int         NOT NULL,
    table_name    text        NOT NULL,
    action        text        NOT NULL CHECK (action IN ('IDENTIFY','ARCHIVE','ANONYMISE','SUPPRESS','DELETE','CHECK')),
    rows_affected int         NOT NULL,
    legal_reason  text,
    executed_by   text        NOT NULL DEFAULT current_user,
    executed_at   timestamptz NOT NULL DEFAULT now()
);

CREATE SCHEMA IF NOT EXISTS finance_archive;                   -- restricted: Finance + auditor only
REVOKE ALL ON SCHEMA finance_archive FROM PUBLIC;
CREATE TABLE IF NOT EXISTS finance_archive.invoice_customers (
    request_id text, customer_id text, first_name text, last_name text,
    billing_address text, postal_code text, city text, country text, retain_until date);
CREATE TABLE IF NOT EXISTS finance_archive.orders (
    request_id text, order_id text, customer_id text, order_date text, status text, channel text,
    shipping_country text, total_amount_eur text, retain_until date);
CREATE TABLE IF NOT EXISTS finance_archive.order_items (
    request_id text, order_item_id text, order_id text, product_id text, quantity text, unit_price_eur text,
    retain_until date);
CREATE TABLE IF NOT EXISTS finance_archive.payments (                -- no card_last4 column at all
    request_id text, payment_id text, order_id text, payment_date text, method text, amount text,
    currency text, status text, retain_until date);

CREATE TABLE IF NOT EXISTS governance.marketing_suppression (
    email_hmac text PRIMARY KEY,                                -- HMAC-SHA256(email, secret key): no readable email
    request_id text NOT NULL,
    added_at   timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS private.suppression_key (key text NOT NULL);   -- private schema: admin only
INSERT INTO private.suppression_key SELECT encode(gen_random_bytes(32), 'hex')
WHERE NOT EXISTS (SELECT FROM private.suppression_key);

-- 1. Identify every account of the person (runbook section 1) -------------------------------------
-- Temporary table: disappears at COMMIT, so the IDs are never stored anywhere by this script.
CREATE TEMP TABLE erasure_target ON COMMIT DROP AS
SELECT DISTINCT customer_id
FROM raw.customers
WHERE customer_id = '10423'
   OR lower(trim(email)) = (SELECT lower(trim(email)) FROM raw.customers WHERE customer_id = '10423' LIMIT 1);

CREATE TEMP TABLE erasure_orders ON COMMIT DROP AS
SELECT DISTINCT order_id FROM raw.orders WHERE customer_id IN (SELECT customer_id FROM erasure_target);

-- Safety net: section 1 found exactly 2 accounts. Anything else = stop and roll everything back.
DO $$ BEGIN
  IF (SELECT count(*) FROM erasure_target) <> 2 THEN
    RAISE EXCEPTION 'Expected 2 accounts for DSAR-2026-014, found % - aborting', (SELECT count(*) FROM erasure_target);
  END IF;
END $$;

INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 1, 'raw.customers', 'IDENTIFY', count(*), 'Accounts matched on id + email (runbook section 1)'
FROM erasure_target;

-- 2. Stop marketing first (Art. 21(3): objection applies immediately) ----------------------------
WITH s AS (
  INSERT INTO governance.marketing_suppression (email_hmac, request_id)
  SELECT DISTINCT encode(hmac(lower(trim(c.email)), k.key, 'sha256'), 'hex'), 'DSAR-2026-014'
  FROM raw.customers c CROSS JOIN private.suppression_key k
  WHERE c.customer_id IN (SELECT customer_id FROM erasure_target) AND coalesce(trim(c.email), '') <> ''
  ON CONFLICT (email_hmac) DO NOTHING
  RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 2, 'governance.marketing_suppression', 'SUPPRESS', count(*),
       'Art. 21(3) objection to marketing: keyed hash only, blocks re-import / re-mailing' FROM s;

-- 3. Archive what accounting law requires (Art. 17(3)(b), Code de commerce L123-22: 10 years) -----
-- retain_until = 31 Dec of (year of the order + 10)
WITH a AS (
  INSERT INTO finance_archive.orders
  SELECT 'DSAR-2026-014', o.order_id, o.customer_id, o.order_date, o.status, o.channel, o.shipping_country,
         o.total_amount_eur,
         make_date(extract(year FROM coalesce(nullif(o.order_date, '')::date, current_date))::int + 10, 12, 31)
  FROM raw.orders o
  WHERE o.order_id IN (SELECT order_id FROM erasure_orders)
    AND NOT EXISTS (SELECT FROM finance_archive.orders f WHERE f.order_id = o.order_id)
  RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 3, 'finance_archive.orders', 'ARCHIVE', count(*),
       'Accounting records 10 years (Code de commerce L123-22), Art. 17(3)(b)' FROM a;

WITH a AS (
  INSERT INTO finance_archive.order_items
  SELECT 'DSAR-2026-014', i.order_item_id, i.order_id, i.product_id, i.quantity, i.unit_price_eur, f.retain_until
  FROM raw.order_items i
  JOIN (SELECT DISTINCT order_id, retain_until FROM finance_archive.orders) f ON f.order_id = i.order_id
  WHERE i.order_id IN (SELECT order_id FROM erasure_orders)
    AND NOT EXISTS (SELECT FROM finance_archive.order_items x WHERE x.order_item_id = i.order_item_id)
  RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 3, 'finance_archive.order_items', 'ARCHIVE', count(*),
       'Invoice lines, same 10-year accounting obligation' FROM a;

WITH a AS (
  INSERT INTO finance_archive.payments                         -- card_last4 deliberately NOT copied
  SELECT 'DSAR-2026-014', p.payment_id, p.order_id, p.payment_date, p.method, p.amount, p.currency, p.status,
         f.retain_until
  FROM raw.payments p
  JOIN (SELECT DISTINCT order_id, retain_until FROM finance_archive.orders) f ON f.order_id = p.order_id
  WHERE p.order_id IN (SELECT order_id FROM erasure_orders)
    AND NOT EXISTS (SELECT FROM finance_archive.payments x WHERE x.payment_id = p.payment_id)
  RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 3, 'finance_archive.payments', 'ARCHIVE', count(*),
       '10-year accounting obligation; card_last4 not archived (ANONYMISE, not needed for accounting)' FROM a;

WITH a AS (
  INSERT INTO finance_archive.invoice_customers                -- only what an invoice must show
  SELECT 'DSAR-2026-014', c.customer_id, c.first_name, c.last_name, c.address, c.postal_code, c.city, c.country,
         (SELECT max(retain_until) FROM finance_archive.orders f WHERE f.customer_id = c.customer_id)
  FROM raw.customers c
  WHERE c.customer_id IN (SELECT customer_id FROM erasure_target)
    AND NOT EXISTS (SELECT FROM finance_archive.invoice_customers x WHERE x.customer_id = c.customer_id)
  RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 3, 'finance_archive.invoice_customers', 'ARCHIVE', count(*),
       'Name + billing address mandatory on invoices (CGI art. 242 nonies A); email, phone, birth date NOT kept' FROM a;

-- 4. Delete everywhere else (children first) ------------------------------------------------------
WITH d AS (DELETE FROM raw.support_tickets WHERE customer_id IN (SELECT customer_id FROM erasure_target) RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 4, 'raw.support_tickets', 'DELETE', count(*), NULL FROM d;

WITH d AS (DELETE FROM raw.marketing_campaign_export
           WHERE customer_id IN (SELECT customer_id FROM erasure_target)
              OR lower(trim(email)) IN (SELECT lower(trim(email)) FROM raw.customers
                                        WHERE customer_id IN (SELECT customer_id FROM erasure_target))
           RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 4, 'raw.marketing_campaign_export', 'DELETE', count(*), NULL FROM d;

WITH d AS (DELETE FROM raw.payments WHERE order_id IN (SELECT order_id FROM erasure_orders) RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 4, 'raw.payments', 'DELETE', count(*), 'Copy kept in finance_archive.payments' FROM d;

WITH d AS (DELETE FROM raw.order_items WHERE order_id IN (SELECT order_id FROM erasure_orders) RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 4, 'raw.order_items', 'DELETE', count(*), 'Copy kept in finance_archive.order_items' FROM d;

WITH d AS (DELETE FROM raw.orders WHERE order_id IN (SELECT order_id FROM erasure_orders) RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 4, 'raw.orders', 'DELETE', count(*), 'Copy kept in finance_archive.orders' FROM d;

WITH d AS (DELETE FROM analytics.orders WHERE customer_id::text IN (SELECT customer_id FROM erasure_target) RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 4, 'analytics.orders', 'DELETE', count(*), NULL FROM d;

WITH d AS (DELETE FROM analytics.customers WHERE customer_id::text IN (SELECT customer_id FROM erasure_target) RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 4, 'analytics.customers', 'DELETE', count(*), 'Views v_customers_masked / v_marketing_audience / v_ds_churn_features follow' FROM d;

WITH d AS (DELETE FROM raw.customers WHERE customer_id IN (SELECT customer_id FROM erasure_target) RETURNING 1)
INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
SELECT 'DSAR-2026-014', 4, 'raw.customers', 'DELETE', count(*), 'Invoice identity kept in finance_archive.invoice_customers' FROM d;

-- 5. Check inside the transaction: nothing left in the operational tables, or roll back -----------
DO $$
DECLARE leftover int;
BEGIN
  SELECT (SELECT count(*) FROM raw.customers                WHERE customer_id IN (SELECT customer_id FROM erasure_target))
       + (SELECT count(*) FROM raw.orders                   WHERE order_id    IN (SELECT order_id FROM erasure_orders))
       + (SELECT count(*) FROM raw.order_items              WHERE order_id    IN (SELECT order_id FROM erasure_orders))
       + (SELECT count(*) FROM raw.payments                 WHERE order_id    IN (SELECT order_id FROM erasure_orders))
       + (SELECT count(*) FROM raw.support_tickets          WHERE customer_id IN (SELECT customer_id FROM erasure_target))
       + (SELECT count(*) FROM raw.marketing_campaign_export WHERE customer_id IN (SELECT customer_id FROM erasure_target))
       + (SELECT count(*) FROM analytics.customers          WHERE customer_id::text IN (SELECT customer_id FROM erasure_target))
       + (SELECT count(*) FROM analytics.orders             WHERE customer_id::text IN (SELECT customer_id FROM erasure_target))
  INTO leftover;
  IF leftover > 0 THEN RAISE EXCEPTION 'Erasure incomplete: % rows left - rolling back', leftover; END IF;
END $$;

INSERT INTO governance.erasure_log (request_id, step, table_name, action, rows_affected, legal_reason)
VALUES ('DSAR-2026-014', 5, 'raw.* + analytics.*', 'CHECK', 0, 'No rows left for the request in operational tables');

SELECT step, table_name, action, rows_affected, legal_reason
FROM governance.erasure_log WHERE request_id = 'DSAR-2026-014' ORDER BY log_id;

COMMIT;

-- Not covered by this SQL (see runbook section 2): re-run dbt build (DuckDB dim_customers / fct_orders),
-- clean the CSV files and CTP outputs, delete the OpenRefine project, backups "beyond use".
