# Team contract - T9 Data Retention & Lifecycle

Everyone uses these names exactly as written here.

This file fixes **names, formats and interfaces only**. The values (periods, clock start events, legal bases, actions per category) are in [policy/retention_schedule.md](policy/retention_schedule.md); the legal hold rules (who requests, who approves, review, scope) are in [policy/legal_hold_procedure.md](policy/legal_hold_procedure.md).

## (a) Retention categories

`customer_account` · `orders_invoices` · `payment_card` · `support_ticket` · `marketing_list` · `analytics` · `logs`

- `analytics` has **no rule in the job**: it follows the purge of its source tables, plus the anonymous aggregate `analytics.sales_monthly_anon`.
- `logs` has **no rule in the job**: it is documented in the policy but not purged by the job.
- `raw.products` holds no personal data: the mapping has a row **"no rule, kept"** for it, so it is not mistaken for a forgotten table.

## (b) Format of `config/retention_rules.yml`

Example (values come from the retention schedule):

```yaml
- rule_id: R03_card_last4            # unique, no personal data
  category: payment_card             # Owner & Lead
  period: "13 months"                # Owner & Lead — valid PostgreSQL interval
  starts: event                      # Owner & Lead — event | end_of_fiscal_year
  action: anonymise                  # Owner & Lead — delete | anonymise | archive
  legal_basis: "End of the chargeback window; not needed for accounting"   # Owner & Lead
  owner: Antoine (Owner & Lead)      # Owner & Lead
  table: raw.payments                # Steward
  key: payment_id                    # Steward
  clock: payment_date                # Steward — a column, or last_activity (computed)
  customer_link: via raw.orders      # Steward
  columns: [card_last4]              # Steward — if anonymise
  archive_to: null                   # Steward — if archive
```

| Field | Filled by | Allowed values |
|---|---|---|
| `rule_id` | Owner & Lead | `R<two digits>_<short_name>`, unique, never reused, no personal data |
| `category` | Owner & Lead | one of the 7 categories in (a) |
| `period` | Owner & Lead | a valid PostgreSQL interval, in quotes: `"3 years"`, `"13 months"` |
| `starts` | Owner & Lead | `event` (the clock date itself) · `end_of_fiscal_year` (end of the fiscal year of the clock date) |
| `action` | Owner & Lead | `delete` · `anonymise` · `archive` |
| `legal_basis` | Owner & Lead | free text; copied into `lifecycle_log.legal_reason` |
| `owner` | Owner & Lead | data owner who answers for the rule: the Owner & Lead (sole data owner) |
| `table`, `key` | Steward | `schema.table` and its id column |
| `clock` | Steward | a date column of the table · `last_activity` (computed per customer) · `<table>.<column>` of the parent when the table has no date (e.g. `order_items` → `raw.orders.order_date`) |
| `customer_link` | Steward | `customer_id` (column in the table) · `via raw.orders` (through `order_id`) · `none` |
| `columns` | Steward | list of columns set to NULL — required if `action: anonymise`, else `[]` |
| `archive_to` | Steward | target table, e.g. `finance_archive.orders` — required if `action: archive`, else `null` |

## (c) Tables

### `governance` (no personal data: ids, counts and rule names only)

| Table | Columns |
|---|---|
| `governance.legal_hold` | `hold_id TEXT PRIMARY KEY` (`'H-001'`), `case_reference TEXT, scope_type TEXT` (`customer` / `order`), `scope_value TEXT, reason TEXT, requested_by TEXT, approved_by_dpo TEXT NOT NULL, start_date DATE NOT NULL, review_date DATE, end_date DATE` |
| `governance.lifecycle_run` | `run_id BIGINT IDENTITY PRIMARY KEY, mode TEXT` (`dry_run` / `execute`), `as_of_date DATE, policy_version TEXT, started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ, status TEXT` (`running` / `success` / `failed`), `executed_by TEXT` |
| `governance.lifecycle_log` | `log_id BIGINT IDENTITY PRIMARY KEY, run_id BIGINT, rule_id TEXT, table_name TEXT, action TEXT` (`DELETE` / `ANONYMISE` / `ARCHIVE` / `CHECK`), `rows_candidate INT, rows_affected INT, rows_skipped_hold INT, hold_ids TEXT[], rows_skipped_bad_date INT, legal_reason TEXT, logged_at TIMESTAMPTZ` |

- **Active hold** at a given `as_of`: `start_date <= as_of AND (end_date IS NULL OR end_date > as_of)`.
- `policy_version` = the version written at the top of the retention schedule.
- `lifecycle_log.action` = the YAML `action` in upper case, plus `CHECK` for the final controls.
- In **dry-run**, `rows_affected` holds the number of rows that **would** be affected.

### `finance_archive` (restricted: Finance and auditor only)

| Table | Columns |
|---|---|
| `finance_archive.orders` | `run_id, order_id, customer_id, order_date, status, channel, shipping_country, total_amount_eur, retain_until DATE` |
| `finance_archive.order_items` | `run_id, order_item_id, order_id, product_id, quantity, unit_price_eur, retain_until DATE` |
| `finance_archive.payments` | `run_id, payment_id, order_id, payment_date, method, amount, currency, status, retain_until DATE` — **no `card_last4`** |
| `finance_archive.invoice_customers` | `run_id, customer_id, first_name, last_name, billing_address, postal_code, city, country, retain_until DATE` |

Columns are those of CTP4 `erase_10423.sql` (TEXT unless typed), with `request_id` replaced by `run_id` (link to `lifecycle_run`).

### `analytics.sales_monthly_anon` (anonymous aggregate kept after purge)

`month DATE, country TEXT, orders_count INT, revenue NUMERIC, customers_in_group INT` — no `customer_id`; every row has at least 5 distinct customers (`customers_in_group >= 5`); smaller groups are merged into `country = 'autre'` (or into the month's largest country), and dropped if still below 5.

## (d) Job interface (agreed before the code exists)

- **How the tests call the job:** through the command line, with `PGDATABASE=shopfast_test`:
  `python project/lifecycle/lifecycle.py --mode dry-run|execute --as-of YYYY-MM-DD [--rules config/retention_rules.yml]`
  The new run is the last row of `governance.lifecycle_run`.
- **Database connection:** environment variables `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, `PGDATABASE`; defaults `localhost`, `5432`, `shopfast_admin`, `shopfast_admin`, `shopfast`. Tests use `PGDATABASE=shopfast_test`.
- **Expiry rule (strict):** a row is expired if `clock + period < as_of`. A row exactly at `clock + period = as_of` is **not** expired.
- **Dates:** today = `2026-12-01`, demo clock = `2029-12-01`.

## (e) How the job reads the ShopFast data

- **Every `raw` column is TEXT.** Clock dates are always read with `governance.safe_date()`; NULL = unreadable → the row is skipped and counted in `rows_skipped_bad_date`. `created_at` is read as a date (time dropped).
- **Rules act on ids, not rows.** `customer_id` (1,241 rows, 1,233 ids) and `order_id` (7 duplicates) are not unique: all rows with the same id are treated together, and `last_activity` is computed per id.
- **No foreign keys in `raw`.** The job deletes children itself, children before parents: tickets, marketing, payments, order lines, orders, customers.
- **Analytics copies:** `analytics.customers` and `analytics.orders` (typed columns: compare with `customer_id::text`) lose the same ids with `DELETE`; the views `v_customers_masked`, `v_marketing_audience`, `v_ds_churn_features` follow. Never re-run `00_setup_analytics.sql` (it drops the views).
- **Orphan orders** (14 orders whose customer does not exist) follow the order rule only.
