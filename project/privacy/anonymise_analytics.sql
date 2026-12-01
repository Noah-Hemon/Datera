CREATE TABLE IF NOT EXISTS analytics.sales_monthly_anon (
  month date,
  country text,
  orders_count int,
  revenue numeric,
  customers_in_group int,
  PRIMARY KEY (month, country)
);

-- Tolérante au schéma : country_code ou country, colonnes typées ou en texte.
-- (to_jsonb(row)->>'col' vaut NULL si la colonne n'existe pas, sans erreur.)
CREATE OR REPLACE FUNCTION analytics.refresh_sales_monthly_anon() RETURNS void
LANGUAGE plpgsql AS $fn$
BEGIN
  WITH cmap(raw_c, code) AS (VALUES
     ('FR','FR'),('FRANCE','FR'),('FRA','FR'),('DE','DE'),('GERMANY','DE'),('ALLEMAGNE','DE'),('DEU','DE'),
     ('ES','ES'),('SPAIN','ES'),('ESPAGNE','ES'),('BE','BE'),('BELGIUM','BE'),('BELGIQUE','BE'),('BEL','BE')),
  base AS (
    SELECT date_trunc('month', governance.safe_date(to_jsonb(o)->>'order_date'))::date AS month,
           coalesce(m.code, 'autre') AS country,
           to_jsonb(o)->>'customer_id' AS customer_id,
           CASE WHEN coalesce(to_jsonb(o)->>'total_amount_eur', to_jsonb(o)->>'total_amount')
                     ~ '^[0-9]+([.,][0-9]+)?$'
                THEN replace(coalesce(to_jsonb(o)->>'total_amount_eur', to_jsonb(o)->>'total_amount'), ',', '.')::numeric
                ELSE 0 END AS amount
    FROM analytics.orders o
    JOIN analytics.customers c ON to_jsonb(c)->>'customer_id' = to_jsonb(o)->>'customer_id'
    LEFT JOIN cmap m ON m.raw_c = upper(trim(coalesce(to_jsonb(c)->>'country_code', to_jsonb(c)->>'country')))
    WHERE governance.safe_date(to_jsonb(o)->>'order_date') IS NOT NULL),
  g1 AS (SELECT month, country, count(DISTINCT customer_id) AS k FROM base GROUP BY 1, 2),
  l1 AS (SELECT b.month, b.customer_id, b.amount,
                CASE WHEN g1.k >= 5 THEN b.country ELSE 'autre' END AS country
         FROM base b JOIN g1 ON g1.month = b.month AND g1.country = b.country),
  g2 AS (SELECT month, country, count(DISTINCT customer_id) AS k FROM l1 GROUP BY 1, 2),
  top AS (SELECT DISTINCT ON (month) month, country AS top_country
          FROM g2 WHERE country <> 'autre' ORDER BY month, k DESC),
  l2 AS (SELECT l.month, l.customer_id, l.amount,
                CASE WHEN l.country = 'autre' AND g2.k < 5 AND t.top_country IS NOT NULL
                     THEN t.top_country ELSE l.country END AS country
         FROM l1 l
         JOIN g2 ON g2.month = l.month AND g2.country = l.country
         LEFT JOIN top t ON t.month = l.month),
  agg AS (SELECT month, country, count(*) AS orders_count, sum(amount) AS revenue,
                 count(DISTINCT customer_id) AS customers_in_group
          FROM l2 GROUP BY 1, 2
          HAVING count(DISTINCT customer_id) >= 5)
  INSERT INTO analytics.sales_monthly_anon
  SELECT month, country, orders_count, revenue, customers_in_group FROM agg
  ON CONFLICT (month, country) DO UPDATE SET
    orders_count = GREATEST(analytics.sales_monthly_anon.orders_count, EXCLUDED.orders_count),
    revenue = GREATEST(analytics.sales_monthly_anon.revenue, EXCLUDED.revenue),
    customers_in_group = GREATEST(analytics.sales_monthly_anon.customers_in_group, EXCLUDED.customers_in_group);
END;
$fn$;