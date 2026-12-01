-- CTP 4 - Exercise 4: erasure request DSAR-2026-014 (customer 10423 + duplicate account 11233)
-- Run as shopfast_admin:  docker exec -i shopfast-db psql -U shopfast_admin -d shopfast < erase_10423.sql
-- One transaction: everything is applied or nothing is. NO personal data is written to the log
-- (the e-mail used to find her marketing rows is read from the table itself, not typed in this file).

BEGIN;

-- 0. Audit log (no personal data: only request reference, table, action, counts)
CREATE SCHEMA IF NOT EXISTS governance;
CREATE TABLE IF NOT EXISTS governance.erasure_log (
    log_id        bigserial   PRIMARY KEY,
    request_ref   text        NOT NULL,
    executed_at   timestamptz NOT NULL DEFAULT now(),
    executed_by   text        NOT NULL DEFAULT current_user,
    target        text        NOT NULL,
    action        text        NOT NULL CHECK (action IN ('DELETE','ANONYMISE','KEEP','VERIFY')),
    rows_affected integer     NOT NULL,
    legal_basis   text
);

-- Both accounts of the same person (found by e-mail + phone + address + birth date, not by surname)
CREATE TEMP TABLE _target ON COMMIT DROP AS
SELECT DISTINCT customer_id, lower(trim(email)) AS email
FROM raw.customers WHERE customer_id IN ('10423', '11233');

-- 1. raw.customers -> ANONYMISE (customer_id stays as an anonymous key for the orders we must keep)
WITH x AS (
    UPDATE raw.customers
       SET first_name = 'ERASED', last_name = 'ERASED', email = NULL, phone = NULL, birth_date = NULL,
           address = NULL, city = NULL, postal_code = NULL, marketing_consent = 'false', loyalty_tier = NULL
     WHERE customer_id IN (SELECT customer_id FROM _target)
 RETURNING 1)
INSERT INTO governance.erasure_log (request_ref, target, action, rows_affected, legal_basis)
SELECT 'DSAR-2026-014', 'raw.customers', 'ANONYMISE', count(*), 'GDPR art. 17: identity removed, id kept as anonymous key' FROM x;

-- 2. analytics.customers (derived copy) -> ANONYMISE
WITH x AS (
    UPDATE analytics.customers
       SET first_name = 'ERASED', last_name = 'ERASED', email = NULL, phone = NULL, birth_year = NULL,
           city = NULL, postal_code = NULL, has_marketing_consent = false, loyalty_tier = NULL
     WHERE customer_id IN (SELECT customer_id::int FROM _target)
 RETURNING 1)
INSERT INTO governance.erasure_log (request_ref, target, action, rows_affected, legal_basis)
SELECT 'DSAR-2026-014', 'analytics.customers', 'ANONYMISE', count(*), 'Derived copy follows the source' FROM x;

-- 3. Orders and payments -> KEEP (accounting records, 10 years); card_last4 is removed
INSERT INTO governance.erasure_log (request_ref, target, action, rows_affected, legal_basis)
SELECT 'DSAR-2026-014', 'raw.orders', 'KEEP', count(*), 'Legal obligation: accounting records, 10 years (GDPR art. 17(3)(b))'
FROM raw.orders WHERE customer_id IN (SELECT customer_id FROM _target);

INSERT INTO governance.erasure_log (request_ref, target, action, rows_affected, legal_basis)
SELECT 'DSAR-2026-014', 'analytics.orders', 'KEEP', count(*), 'Same orders as raw.orders'
FROM analytics.orders WHERE customer_id IN (SELECT customer_id::int FROM _target);

INSERT INTO governance.erasure_log (request_ref, target, action, rows_affected, legal_basis)
SELECT 'DSAR-2026-014', 'raw.payments', 'KEEP', count(*), 'Legal obligation: accounting records, 10 years (amounts, dates)'
FROM raw.payments WHERE order_id IN (SELECT order_id FROM raw.orders WHERE customer_id IN (SELECT customer_id FROM _target));

WITH x AS (
    UPDATE raw.payments SET card_last4 = NULL
     WHERE order_id IN (SELECT order_id FROM raw.orders WHERE customer_id IN (SELECT customer_id FROM _target))
       AND card_last4 IS NOT NULL
 RETURNING 1)
INSERT INTO governance.erasure_log (request_ref, target, action, rows_affected, legal_basis)
SELECT 'DSAR-2026-014', 'raw.payments.card_last4', 'ANONYMISE', count(*), 'Not needed for accounting' FROM x;

-- 4. Support tickets -> DELETE (she asked for it, no legal reason to keep)
WITH x AS (
    DELETE FROM raw.support_tickets WHERE customer_id IN (SELECT customer_id FROM _target) RETURNING 1)
INSERT INTO governance.erasure_log (request_ref, target, action, rows_affected, legal_basis)
SELECT 'DSAR-2026-014', 'raw.support_tickets', 'DELETE', count(*), 'GDPR art. 17, no retention duty' FROM x;

-- 5. Marketing export -> DELETE (by customer id or by e-mail of either account)
WITH x AS (
    DELETE FROM raw.marketing_campaign_export
     WHERE customer_id IN (SELECT customer_id FROM _target)
        OR lower(trim(email)) IN (SELECT email FROM _target WHERE email IS NOT NULL)
 RETURNING 1)
INSERT INTO governance.erasure_log (request_ref, target, action, rows_affected, legal_basis)
SELECT 'DSAR-2026-014', 'raw.marketing_campaign_export', 'DELETE', count(*), 'GDPR art. 17 and art. 21 (objection to marketing)' FROM x;

-- 6. Built-in verification: if anything personal is left, raise an error and the whole transaction rolls back
DO $$
DECLARE n int;
BEGIN
    SELECT count(*) INTO n FROM raw.customers
     WHERE customer_id IN (SELECT customer_id FROM _target)
       AND (email IS NOT NULL OR phone IS NOT NULL OR address IS NOT NULL OR birth_date IS NOT NULL
            OR city IS NOT NULL OR postal_code IS NOT NULL OR first_name <> 'ERASED' OR last_name <> 'ERASED');
    IF n > 0 THEN RAISE EXCEPTION 'raw.customers still holds personal data (% rows)', n; END IF;

    SELECT count(*) INTO n FROM analytics.customers
     WHERE customer_id IN (SELECT customer_id::int FROM _target)
       AND (email IS NOT NULL OR phone IS NOT NULL OR birth_year IS NOT NULL OR city IS NOT NULL OR postal_code IS NOT NULL);
    IF n > 0 THEN RAISE EXCEPTION 'analytics.customers still holds personal data (% rows)', n; END IF;

    SELECT count(*) INTO n FROM raw.support_tickets WHERE customer_id IN (SELECT customer_id FROM _target);
    IF n > 0 THEN RAISE EXCEPTION 'support tickets left (% rows)', n; END IF;

    SELECT count(*) INTO n FROM raw.marketing_campaign_export
     WHERE customer_id IN (SELECT customer_id FROM _target)
        OR lower(trim(email)) IN (SELECT email FROM _target WHERE email IS NOT NULL);
    IF n > 0 THEN RAISE EXCEPTION 'marketing rows left (% rows)', n; END IF;

    INSERT INTO governance.erasure_log (request_ref, target, action, rows_affected, legal_basis)
    VALUES ('DSAR-2026-014', 'all targets', 'VERIFY', 0, 'All in-database checks passed (0 personal rows left)');
END $$;

COMMIT;

-- Show the log of this request
SELECT log_id, target, action, rows_affected FROM governance.erasure_log WHERE request_ref = 'DSAR-2026-014' ORDER BY log_id;