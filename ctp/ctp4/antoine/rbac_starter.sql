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
REVOKE ALL ON ALL TABLES IN SCHEMA analytics FROM PUBLIC;
REVOKE ALL ON SCHEMA analytics FROM PUBLIC;
GRANT USAGE ON SCHEMA analytics TO analyst, marketing, data_science, support_fr;

-- 3. TODO: view analytics.v_customers_masked for analysts:
--          customer_id, first initial, email masked like c***@orange.fr (regexp_replace), country_code, loyalty_tier,
--          birth decade instead of birth year. GRANT SELECT to analyst (+ analytics.orders)
DROP VIEW IF EXISTS analytics.v_customers_masked;
CREATE VIEW analytics.v_customers_masked AS
SELECT customer_id,
       left(first_name, 1) || '.'                          AS first_initial,
       regexp_replace(email, '^(.)[^@]*@', '\1***@')       AS email_masked,
       city,
       left(postal_code, 2)                                AS department,
       country_code,
       loyalty_tier,
       has_marketing_consent,
       (birth_year / 10 * 10)                              AS birth_decade
FROM analytics.customers;
GRANT SELECT ON analytics.v_customers_masked TO analyst;
GRANT SELECT ON analytics.orders TO analyst;

-- 4. TODO: view analytics.v_marketing_audience: only customers with has_marketing_consent, only the columns
--          an email campaign needs. GRANT SELECT to marketing
DROP VIEW IF EXISTS analytics.v_marketing_audience;
CREATE VIEW analytics.v_marketing_audience AS
SELECT customer_id, first_name, email, country_code
FROM analytics.customers
WHERE has_marketing_consent;
GRANT SELECT ON analytics.v_marketing_audience TO marketing;

-- 5. TODO: view analytics.v_ds_churn_features: replace customer_id by a SALTED hash
--          encode(sha256(convert_to(customer_id::text || ':your-salt', 'UTF8')), 'hex'), add order features.
--          GRANT SELECT to data_science
-- NB: in production use a secret key kept outside the DB / Git (HMAC), not a literal salt.
DROP VIEW IF EXISTS analytics.v_ds_churn_features;
CREATE VIEW analytics.v_ds_churn_features AS
SELECT encode(sha256(convert_to(c.customer_id::text || ':shopfast-ctp4-salt', 'UTF8')), 'hex') AS customer_pseudo_id,
       c.country_code,
       left(c.postal_code, 2)              AS department,
       (c.birth_year / 10 * 10)            AS birth_decade,
       c.loyalty_tier,
       COALESCE(o.nb_orders, 0)            AS nb_orders,
       COALESCE(o.total_spent_eur, 0)      AS total_spent_eur,
       o.last_order_date,
       (CURRENT_DATE - o.last_order_date)  AS days_since_last_order
FROM analytics.customers c
LEFT JOIN (SELECT customer_id, count(*) AS nb_orders, sum(total_amount_eur) AS total_spent_eur,
                  max(order_date) AS last_order_date
           FROM analytics.orders GROUP BY customer_id) o USING (customer_id);
GRANT SELECT ON analytics.v_ds_churn_features TO data_science;

-- 6. TODO: support_fr may read customer_id, first_name, last_name, phone, country_code of FRENCH customers only:
--          column-level GRANT + ALTER TABLE ... ENABLE ROW LEVEL SECURITY + CREATE POLICY ... USING (country_code = 'FR')
GRANT SELECT (customer_id, first_name, last_name, phone, country_code) ON analytics.customers TO support_fr;
ALTER TABLE analytics.customers ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS fr_only ON analytics.customers;
CREATE POLICY fr_only ON analytics.customers FOR SELECT TO support_fr USING (country_code = 'FR');
-- The table owner (admin) bypasses RLS, so the views above still see every row.