# ShopFast - Retention Schedule

**Version:** 1.0 (2026-12-01) · **Owner & Lead (data owner of every category):** Antoine · **Approved by DPO on:** pending · **Review:** every 12 months

The version above is the `policy_version` written by the lifecycle job in `governance.lifecycle_run`.

## 1. Purpose and scope

Personal data must not be kept longer than its purpose requires (GDPR art. 5(1)(e), storage limitation), and ShopFast must be able to prove it (art. 5(2), accountability). This schedule sets, for each data category, **how long** data is kept, **from which event**, **why**, and **what happens at the end**. The lifecycle job applies it through [`config/retention_rules.yml`](../config/retention_rules.yml); names and formats are fixed in the [team contract](../CONTRACT.md).

**In scope:** PostgreSQL database `shopfast`, schemas `raw`, `analytics`, `finance_archive`, `governance`.

**Out of scope:** the dbt DuckDB from CTP3 (`shopfast.duckdb`, `dim_customers`, `fct_orders`) and the source CSV files in `shopfast-kit/data`.
> dbt reads the CSV files, not the purged database: in production, it would read PostgreSQL after the purge so that deletions propagate, and the source files would follow the same retention rules.

**Rule for copies:** a copy (export, CSV, notebook) never lives longer than its source.

## 2. Retention schedule

| Category | Tables | Period | Clock starts | Legal or business reason | Action at the end |
|---|---|---|---|---|---|
| `customer_account` | `raw.customers`, `analytics.customers` | 3 years | Customer's **last activity** (§3.1) | Customer relationship + 3 years (CNIL standard for customer management) | **Delete** the customer and all linked rows. If the customer has orders: billing identity copied first to `finance_archive.invoice_customers`, and orders not yet archived are **archived early** |
| `orders_invoices` | `raw.orders`, `raw.order_items`, `raw.payments`, `analytics.orders` | 3 years in `raw`, 10 years in total | **End of the fiscal year** of the order (§3.2) | Accounting records kept 10 years (Code de commerce L123-22; GDPR art. 17(3)(b)). Active use for returns and the 2-year legal guarantee, hence 3 years in `raw` | **Archive** to `finance_archive` (Finance and auditor only), then delete at 10 years |
| `payment_card` | `raw.payments.card_last4` (column only) | 13 months | `payment_date` | End of the card chargeback window; not needed for accounting | **Anonymise**: `card_last4` set to NULL. Never copied to `finance_archive` |
| `support_ticket` | `raw.support_tickets` | 3 years | `created_at` (the data has no closure date) | After-sales service and defence in a customer dispute | **Delete** the whole ticket, free text included |
| `marketing_list` | `raw.marketing_campaign_export` | 3 years | Customer's **last activity** (the export has no date) | Consent (GDPR art. 6(1)(a), CPCE L34-5); CNIL: prospects kept 3 years after last contact | **Delete** the row |
| `analytics` | `analytics.*`, `analytics.sales_monthly_anon` | Row-level copies: same as their source · Anonymous aggregate: no limit | Same as source | Reporting. An anonymous aggregate is outside GDPR | Row-level copies are **deleted with their source** (no rule of their own). The aggregate is kept only if anonymous: no `customer_id`, every group has **at least 5 distinct customers** (`customers_in_group >= 5`), smaller groups merged into `country = 'autre'` |
| `logs` | `governance.lifecycle_run`, `governance.lifecycle_log`, `governance.legal_hold` | 5 years | Run date / end of the hold | Proof of compliance (GDPR art. 5(2)); civil limitation period (Code civil art. 2224) | **Delete** — documented here, **not purged by the job**. These tables hold no personal data |
| `logs` (backups) | Database backups, PostgreSQL logs | Backups: 30 days (rolling) · Logs: 12 months | Backup date / log entry date | Disaster recovery; security investigation (CNIL: 6 to 12 months) | **Overwritten / deleted** by rotation, **not by the job**. A backup is never restored without re-running the lifecycle job, so purged rows do not come back |
| `finance_archive` | `finance_archive.*`, incl. `invoice_customers` | 10 years after the end of the fiscal year | End of the fiscal year of the order (`retain_until`) | Accounting obligation (L123-22): an invoice must show the customer's name and billing address | **Delete** at `retain_until` (not done by the job yet: bonus B2) |
| — | `raw.products` | No rule, kept | — | Product catalogue: no personal data | None |

## 3. Rules that apply to every category

### 3.1 Last activity of a customer
`last_activity` = the **latest** of: `signup_date`, the customer's last `order_date`, the customer's last ticket `created_at`. It is computed per `customer_id` (an id can appear on several rows).

### 3.2 Fiscal year
ShopFast's fiscal year is the **calendar year**: it ends on **31 December**. An order of 2025 starts its clock on 2025-12-31.

### 3.3 Expiry
A row is expired when `clock start + period < as-of date` (strict). On the exact day it is not expired yet.

### 3.4 Dates that cannot be trusted
- **Unreadable date** (empty, wrong format): the row is **never deleted**. It is skipped, counted in `rows_skipped_bad_date`, and reported to the Steward.
- **Ambiguous date** (day and month both ≤ 12, e.g. `04-10-2025`): read with the **separator convention** measured on the data: `/` = day first (`DD/MM/YYYY`), `-` = month first (`MM-DD-YYYY`). The 141 unambiguous dates follow it with no exception (see [mapping/date_quality_findings.md](../mapping/date_quality_findings.md)). A date that matches no known format is **unreadable** and is never deleted.
- **Date in the future** (orders dated 2027): read as written; the row is simply not expired. It is reported as a quality issue.

### 3.5 Orders without a known customer
The 14 orders whose `customer_id` does not exist follow the `orders_invoices` rule only.

### 3.6 When in doubt, do not delete
An unreadable date, an active legal hold or a failed final check stops the deletion. The job writes the reason in `governance.lifecycle_log`. A dry-run is always run before an execute.

### 3.7 Legal hold
An active legal hold suspends deletion **and** archiving of the data in its scope. It never blocks the deletion of marketing data. See [legal_hold_procedure.md](legal_hold_procedure.md).

### 3.8 Withdrawn marketing consent
When a customer withdraws consent or objects to marketing (GDPR art. 21, CPCE L34-5), their marketing data is deleted **immediately**, not after 3 years. This is handled by the objection process, **outside the job**: a rule in `retention_rules.yml` can only select rows by date, not by `marketing_consent`. Today no row of the marketing export belongs to a customer without consent.

### 3.9 Cancelled orders (known simplification)
A cancelled order without a payment is not an invoice, so the 10-year accounting obligation does not apply to it. For simplicity it follows the same rule as other orders (archived after 3 years). A dedicated rule would need to select rows by `status`, which `retention_rules.yml` cannot do yet.

## 4. Rules in the job

| Rule | Category | Table | Period | Starts | Action |
|---|---|---|---|---|---|
| `R01_customer_inactive` | `customer_account` | `raw.customers` | 3 years | last activity | delete |
| `R02_orders_archive` | `orders_invoices` | `raw.orders` | 3 years | end of fiscal year | archive |
| `R03_card_last4` | `payment_card` | `raw.payments` | 13 months | `payment_date` | anonymise |
| `R04_order_items_archive` | `orders_invoices` | `raw.order_items` | 3 years | end of fiscal year of the order | archive |
| `R05_payments_archive` | `orders_invoices` | `raw.payments` | 3 years | end of fiscal year of the order | archive |
| `R06_support_ticket` | `support_ticket` | `raw.support_tickets` | 3 years | `created_at` | delete |
| `R07_marketing_list` | `marketing_list` | `raw.marketing_campaign_export` | 3 years | last activity | delete |

The machine-readable version is [`config/retention_rules.yml`](../config/retention_rules.yml).

## Annex - Expected outcome

What the job must do at three dates. Quality & Privacy writes the tests from this table, not from the code. The exact row counts are computed by the Steward in [`mapping/expected_counts.md`](../mapping/expected_counts.md).

| Data | Today `2026-12-01` | +2 years `2028-12-01` | +3 years `2029-12-01` |
|---|---|---|---|
| Customers | Deleted if last activity before **2023-12-01** (backlog: signed up in 2021–2023, no order, no ticket) | Deleted if last activity before **2025-12-01** | Deleted if last activity before **2026-12-01** |
| Billing identity of a deleted customer with orders | Copied to `finance_archive.invoice_customers` | same | same |
| Orders, order lines, payments of 2025 | Kept in `raw` | Kept in `raw` (clock ends 2028-12-31) | **Archived** to `finance_archive` |
| Orders, order lines, payments of 2026 | Kept | Kept | **Kept**, except those of a deleted customer (archived early) |
| `card_last4` | NULL if paid before **2025-11-01** (backlog) | All NULL | All NULL |
| Support tickets (all from 2026) | Kept | Kept | **Deleted** (all created before 2026-12-01) |
| Marketing export | Deleted with the same customers as above | same | same |
| Customer under an active legal hold | Kept, with all linked rows; skip logged with its `hold_id` | same | same — deleted at the next run once the hold has ended |
| Row with an unreadable date | Kept, counted in `rows_skipped_bad_date` | same | same |
| Any dry-run | **No data changed**; only `lifecycle_run` and `lifecycle_log` are written | same | same |
