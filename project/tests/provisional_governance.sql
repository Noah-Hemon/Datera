CREATE SCHEMA IF NOT EXISTS governance;
CREATE SCHEMA IF NOT EXISTS finance_archive;

CREATE TABLE governance.legal_hold (
  hold_id text PRIMARY KEY, case_reference text, scope_type text, scope_value text,
  reason text, requested_by text, approved_by_dpo text, start_date date,
  review_date date, end_date date
);
CREATE TABLE governance.lifecycle_run (
  run_id serial PRIMARY KEY, mode text, as_of_date date, started_at timestamptz,
  finished_at timestamptz, status text, executed_by text
);
CREATE TABLE governance.lifecycle_log (
  run_id int, rule_id text, table_name text, action text, rows_candidate int,
  rows_affected int, rows_skipped_hold int, hold_ids text,
  rows_skipped_bad_date int, legal_reason text
);
CREATE TABLE finance_archive.invoice_customers (
  customer_id text, name text, billing_address text, retain_until date
);

CREATE OR REPLACE FUNCTION governance.safe_date(t text) RETURNS date
LANGUAGE plpgsql AS $$
BEGIN
  RETURN t::date;
EXCEPTION WHEN others THEN
  RETURN NULL;
END;
$$;
