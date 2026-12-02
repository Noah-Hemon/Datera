-- Run as shopfast_admin after 00_setup_analytics.sql.

DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'analyst') THEN CREATE ROLE analyst NOLOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'marketing') THEN CREATE ROLE marketing NOLOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'data_science') THEN CREATE ROLE data_science NOLOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'support_fr') THEN CREATE ROLE support_fr NOLOGIN; END IF;
END $$;

GRANT analyst TO ana;
GRANT marketing TO mkt;
GRANT data_science TO ds;
GRANT support_fr TO sup_fr;

REVOKE ALL ON SCHEMA raw FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA raw FROM PUBLIC;
REVOKE ALL ON SCHEMA raw FROM analyst, marketing, data_science, support_fr, ana, mkt, ds, sup_fr;
REVOKE ALL ON ALL TABLES IN SCHEMA raw FROM analyst, marketing, data_science, support_fr, ana, mkt, ds, sup_fr;

GRANT USAGE ON SCHEMA analytics TO analyst, marketing, data_science, support_fr;
REVOKE ALL ON ALL TABLES IN SCHEMA analytics
  FROM PUBLIC, analyst, marketing, data_science, support_fr, ana, mkt, ds, sup_fr;

CREATE OR REPLACE VIEW analytics.v_customers_masked
WITH (security_barrier = true) AS
SELECT customer_id,
       left(first_name, 1) || '.' AS first_initial,
       regexp_replace(email, '^(.)[^@]*@', '\1***@') AS email_masked,
       country_code,
       loyalty_tier,
       (birth_year / 10) * 10 AS birth_decade
FROM analytics.customers;
GRANT SELECT ON analytics.v_customers_masked TO analyst;
GRANT SELECT ON analytics.orders TO analyst;

CREATE OR REPLACE VIEW analytics.v_marketing_audience
WITH (security_barrier = true) AS
SELECT customer_id, first_name, email, loyalty_tier
FROM analytics.customers
WHERE has_marketing_consent IS TRUE
  AND email IS NOT NULL;
GRANT SELECT ON analytics.v_marketing_audience TO marketing;

CREATE OR REPLACE VIEW analytics.v_ds_churn_features
WITH (security_barrier = true) AS
SELECT encode(
         sha256(convert_to(c.customer_id::text || ':ctp04-training-salt', 'UTF8')),
         'hex'
       ) AS customer_pseudo_id,
       c.country_code,
       c.loyalty_tier,
       (c.birth_year / 10) * 10 AS birth_decade,
       count(o.order_id) AS orders_count,
       max(o.order_date) AS last_order_date,
       coalesce(sum(o.total_amount_eur), 0)::numeric(12, 2) AS total_spent
FROM analytics.customers AS c
LEFT JOIN analytics.orders AS o USING (customer_id)
GROUP BY c.customer_id, c.country_code, c.loyalty_tier, c.birth_year;
GRANT SELECT ON analytics.v_ds_churn_features TO data_science;

GRANT SELECT (customer_id, first_name, last_name, phone, country_code)
  ON analytics.customers TO support_fr;
ALTER TABLE analytics.customers ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS support_fr_only ON analytics.customers;
CREATE POLICY support_fr_only ON analytics.customers
  FOR SELECT TO support_fr USING (country_code = 'FR');
