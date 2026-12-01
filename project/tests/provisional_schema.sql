CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE raw.customers (
  customer_id text, first_name text, last_name text, email text, phone text,
  birth_date text, address text, city text, postal_code text, country text,
  signup_date text, marketing_consent text, loyalty_tier text
);
CREATE TABLE raw.orders (
  order_id text, customer_id text, order_date text, status text, channel text,
  shipping_country text, total_amount_eur text
);
CREATE TABLE raw.payments (
  payment_id text, order_id text, payment_date text, method text, amount text,
  currency text, card_last4 text, status text
);
CREATE TABLE raw.support_tickets (
  ticket_id text, customer_id text, created_at text, channel text, subject text,
  message text, agent_notes text
);
CREATE TABLE raw.order_items (
  order_item_id text, order_id text, product_id text, quantity text,
  unit_price_eur text
);
CREATE TABLE raw.marketing_campaign_export (
  customer_id text, email text, first_name text, loyalty_tier text, campaign text
);
CREATE TABLE raw.products (
  product_id text, sku text, product_name text, category text, unit_price_eur text,
  supplier text, is_active text
);

CREATE TABLE analytics.customers AS TABLE raw.customers WITH NO DATA;
CREATE TABLE analytics.orders AS TABLE raw.orders WITH NO DATA;
