-- CTP 4 - Exercise 2 STARTER (run as shopfast_admin after 00_setup_analytics.sql)
-- Goal: each job sees only what it needs. Check with:  python test_access.py

-- 1. Group roles = jobs, not people (done for you)
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'analyst')      THEN CREATE ROLE analyst NOLOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'marketing')    THEN CREATE ROLE marketing NOLOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'data_science') THEN CREATE ROLE data_science NOLOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'support_fr')   THEN CREATE ROLE support_fr NOLOGIN; END IF;
END $$;
GRANT analyst TO ana; GRANT marketing TO mkt; GRANT data_science TO ds; GRANT support_fr TO sup_fr;

-- 2. TODO: make sure nobody but the admin can read schema raw (REVOKE ... FROM PUBLIC)
--          and give USAGE on schema analytics to the 4 group roles
REVOKE ALL ON SCHEMA raw FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA raw FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA analytics FROM PUBLIC;   -- start from zero, grant view by view below
GRANT USAGE ON SCHEMA analytics TO analyst, marketing, data_science, support_fr;

-- 3. TODO: view analytics.v_customers_masked for analysts:
--          customer_id, first initial, email masked like c***@orange.fr (regexp_replace), country_code, loyalty_tier,
--          birth decade instead of birth year. GRANT SELECT to analyst (+ analytics.orders)
-- A view runs with its owner's rights (shopfast_admin), so analysts read the view without any right on the table.
CREATE OR REPLACE VIEW analytics.v_customers_masked AS
SELECT customer_id,
       left(first_name, 1) || '.'                      AS first_initial,   -- Marie -> M.
       regexp_replace(email, '^(.)[^@]*@', '\1***@')   AS email_masked,    -- claire.dupont@orange.fr -> c***@orange.fr
       country_code,
       loyalty_tier,
       (birth_year / 10) * 10                          AS birth_decade     -- 1987 -> 1980
FROM analytics.customers;
GRANT SELECT ON analytics.v_customers_masked, analytics.orders TO analyst;

-- 4. TODO: view analytics.v_marketing_audience: only customers with has_marketing_consent, only the columns
--          an email campaign needs. GRANT SELECT to marketing
-- Same columns as the existing marketing_campaign_export (+ country_code to pick the email language).
CREATE OR REPLACE VIEW analytics.v_marketing_audience AS
SELECT customer_id, email, first_name, country_code, loyalty_tier
FROM analytics.customers
WHERE has_marketing_consent;                                              -- no consent -> not in the audience
GRANT SELECT ON analytics.v_marketing_audience TO marketing;

-- 5. TODO: view analytics.v_ds_churn_features: replace customer_id by a SALTED hash
--          encode(sha256(convert_to(customer_id::text || ':your-salt', 'UTF8')), 'hex'), add order features.
--          GRANT SELECT to data_science
-- Salt kept in a table only the admin can read: a salt written inside the view would be visible to ds
-- through pg_views / \d+ and they could rebuild the id -> hash table. Created once, so hashes stay stable.
CREATE SCHEMA IF NOT EXISTS private;
REVOKE ALL ON SCHEMA private FROM PUBLIC;
CREATE TABLE IF NOT EXISTS private.pseudo_salt (salt text NOT NULL);
INSERT INTO private.pseudo_salt (salt)
SELECT gen_random_uuid()::text WHERE NOT EXISTS (SELECT FROM private.pseudo_salt);

CREATE OR REPLACE VIEW analytics.v_ds_churn_features AS
SELECT encode(sha256(convert_to(c.customer_id::text || ':' || s.salt, 'UTF8')), 'hex') AS customer_key,
       c.country_code,
       c.loyalty_tier,
       (c.birth_year / 10) * 10                                     AS birth_decade,
       c.has_marketing_consent,
       count(o.order_id)                                            AS nb_orders,
       count(o.order_id) FILTER (WHERE o.status IN ('cancelled', 'canceled', 'returned')) AS nb_cancelled_or_returned,
       coalesce(sum(o.total_amount_eur), 0)                         AS total_spent_eur,
       round(coalesce(avg(o.total_amount_eur), 0), 2)               AS avg_order_eur,
       max(o.order_date)                                            AS last_order_date,
       current_date - max(o.order_date)                             AS days_since_last_order
FROM analytics.customers c
CROSS JOIN private.pseudo_salt s
LEFT JOIN analytics.orders o ON o.customer_id = c.customer_id
GROUP BY c.customer_id, s.salt, c.country_code, c.loyalty_tier, c.birth_year, c.has_marketing_consent;
GRANT SELECT ON analytics.v_ds_churn_features TO data_science;

-- 6. TODO: support_fr may read customer_id, first_name, last_name, phone, country_code of FRENCH customers only:
--          column-level GRANT + ALTER TABLE ... ENABLE ROW LEVEL SECURITY + CREATE POLICY ... USING (country_code = 'FR')
GRANT SELECT (customer_id, first_name, last_name, phone, country_code) ON analytics.customers TO support_fr;
ALTER TABLE analytics.customers ENABLE ROW LEVEL SECURITY;   -- owner (admin) and the views above are not filtered
DROP POLICY IF EXISTS support_fr_only_fr ON analytics.customers;
CREATE POLICY support_fr_only_fr ON analytics.customers
    FOR SELECT TO support_fr
    USING (country_code = 'FR');

-- 7. Lifecycle governance and financial archive: restricted to administrator/operator roles only.
REVOKE ALL ON SCHEMA governance, finance_archive FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA governance, finance_archive FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA governance, finance_archive FROM PUBLIC;

REVOKE ALL ON SCHEMA governance, finance_archive FROM analyst, marketing, data_science, support_fr;
REVOKE ALL ON ALL TABLES IN SCHEMA governance, finance_archive FROM analyst, marketing, data_science, support_fr;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA governance, finance_archive FROM analyst, marketing, data_science, support_fr;
