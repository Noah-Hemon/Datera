-- Run once as shopfast_admin after 00_setup_analytics.sql.
-- This transaction uses Camille's email only to find her account IDs; the audit log stores no PII.
BEGIN;

CREATE SCHEMA IF NOT EXISTS governance;
CREATE TABLE IF NOT EXISTS governance.erasure_log (
    request_id text NOT NULL,
    table_name text NOT NULL,
    action text NOT NULL,
    rows_affected integer NOT NULL,
    legal_note text NOT NULL,
    done_at timestamptz NOT NULL DEFAULT now(),
    done_by text NOT NULL DEFAULT current_user
);

CREATE TEMP TABLE erase_ids ON COMMIT DROP AS
SELECT DISTINCT customer_id
FROM raw.customers
WHERE lower(trim(email)) = 'camille.rousseau@orange.fr';

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM erase_ids) THEN
    RAISE EXCEPTION 'No customer account matched this erasure request; transaction cancelled';
  END IF;
END $$;

WITH deleted AS (
  DELETE FROM raw.marketing_campaign_export
  WHERE customer_id IN (SELECT customer_id FROM erase_ids)
     OR lower(trim(email)) = 'camille.rousseau@orange.fr'
  RETURNING 1
)
INSERT INTO governance.erasure_log
  (request_id, table_name, action, rows_affected, legal_note)
SELECT 'DSAR-2026-014', 'raw.marketing_campaign_export', 'delete', count(*),
       'Delete campaign copy; promotional processing stopped'
FROM deleted;

WITH deleted AS (
  DELETE FROM raw.support_tickets
  WHERE customer_id IN (SELECT customer_id FROM erase_ids)
     OR lower(message) LIKE '%camille.rousseau@orange.fr%'
  RETURNING 1
)
INSERT INTO governance.erasure_log
  (request_id, table_name, action, rows_affected, legal_note)
SELECT 'DSAR-2026-014', 'raw.support_tickets', 'delete', count(*),
       'Delete support text; no continuing retention need identified'
FROM deleted;

WITH deleted AS (
  DELETE FROM analytics.orders
  WHERE customer_id IN (SELECT customer_id::int FROM erase_ids)
  RETURNING 1
)
INSERT INTO governance.erasure_log
  (request_id, table_name, action, rows_affected, legal_note)
SELECT 'DSAR-2026-014', 'analytics.orders', 'delete', count(*),
       'Remove derived analytics copy; statutory source records are retained separately'
FROM deleted;

WITH updated AS (
  UPDATE raw.customers
  SET first_name = 'ERASED',
      last_name = 'ERASED',
      email = NULL,
      phone = NULL,
      birth_date = NULL,
      address = NULL,
      city = NULL,
      postal_code = NULL,
      country = NULL,
      signup_date = NULL,
      marketing_consent = 'false',
      loyalty_tier = NULL
  WHERE customer_id IN (SELECT customer_id FROM erase_ids)
  RETURNING 1
)
INSERT INTO governance.erasure_log
  (request_id, table_name, action, rows_affected, legal_note)
SELECT 'DSAR-2026-014', 'raw.customers', 'pseudonymise_account', count(*),
       'Remove direct identifiers and profile; retained key is still personal data and is restricted to accounting linkage'
FROM updated;

WITH deleted AS (
  DELETE FROM analytics.customers
  WHERE customer_id IN (SELECT customer_id::int FROM erase_ids)
  RETURNING 1
)
INSERT INTO governance.erasure_log
  (request_id, table_name, action, rows_affected, legal_note)
SELECT 'DSAR-2026-014', 'analytics.customers', 'delete', count(*),
       'Remove derived profile with no statutory retention need'
FROM deleted;

WITH updated AS (
  UPDATE raw.payments
  SET card_last4 = NULL
  WHERE order_id IN (
    SELECT order_id FROM raw.orders
    WHERE customer_id IN (SELECT customer_id FROM erase_ids)
  )
    AND card_last4 IS NOT NULL
  RETURNING 1
)
INSERT INTO governance.erasure_log
  (request_id, table_name, action, rows_affected, legal_note)
SELECT 'DSAR-2026-014', 'raw.payments', 'anonymise_card_fragment', count(*),
       'Remove non-required card fragment; retain accounting fields under restricted access'
FROM updated;

INSERT INTO governance.erasure_log
  (request_id, table_name, action, rows_affected, legal_note)
SELECT 'DSAR-2026-014', 'raw.orders and raw.order_items', 'keep_restricted',
       (SELECT count(*) FROM raw.orders
        WHERE customer_id IN (SELECT customer_id FROM erase_ids))
       + (SELECT count(*) FROM raw.order_items
          WHERE order_id IN (
            SELECT order_id FROM raw.orders
            WHERE customer_id IN (SELECT customer_id FROM erase_ids)
          )),
       'Retain only statutory accounting records for 10 years from financial-year end; access restricted'
;

INSERT INTO governance.erasure_log
  (request_id, table_name, action, rows_affected, legal_note)
SELECT 'DSAR-2026-014', 'raw.payments', 'keep_restricted',
       (SELECT count(*) FROM raw.payments
        WHERE order_id IN (
          SELECT order_id FROM raw.orders
          WHERE customer_id IN (SELECT customer_id FROM erase_ids)
        )),
       'Retain required accounting fields for 10 years from financial-year end; access restricted'
;

COMMIT;

-- Verification: expected zero for direct account data, tickets, marketing and analytics copies.
SELECT count(*) AS direct_account_identifiers_remaining
FROM raw.customers
WHERE lower(trim(email)) = 'camille.rousseau@orange.fr'
   OR customer_id IN ('10423', '11233')
      AND (email IS NOT NULL OR phone IS NOT NULL OR address IS NOT NULL
           OR city IS NOT NULL OR postal_code IS NOT NULL OR birth_date IS NOT NULL
           OR first_name <> 'ERASED' OR last_name <> 'ERASED'
           OR marketing_consent <> 'false');

SELECT count(*) AS linked_support_tickets_remaining
FROM raw.support_tickets
WHERE customer_id IN ('10423', '11233')
   OR lower(message) LIKE '%camille.rousseau@orange.fr%';

SELECT count(*) AS campaign_rows_remaining
FROM raw.marketing_campaign_export
WHERE customer_id IN ('10423', '11233')
   OR lower(trim(email)) = 'camille.rousseau@orange.fr';

SELECT count(*) AS derived_analytics_orders_remaining
FROM analytics.orders WHERE customer_id IN (10423, 11233);

SELECT request_id, table_name, action, rows_affected, legal_note, done_at, done_by
FROM governance.erasure_log
WHERE request_id = 'DSAR-2026-014'
ORDER BY done_at, table_name;
