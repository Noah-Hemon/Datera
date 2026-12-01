# Erasure runbook — request DSAR-2026-014 (Camille Rousseau)

**Deadline:** 2027-01-01 (one month from receipt on 2026-12-01; DPO/Owner to confirm any calendar adjustment)
**Owner of the decision:** ShopFast business/data owner (name to record)   **DPO informed on:** pending   **Executed by (custodian):** pending

This runbook and its scripts are prepared but **not executed**. The DPO must approve the retention decisions and the Owner must authorize execution. Record actual names and timestamps before sending the customer response.

## 1. Identify the person (all accounts!)
| System / table | How we searched | IDs found |
|---|---|---|
| raw.customers | Exact normalized name/contact match, then checked duplicate customer records | 10423 and 11233 (same person; two account rows) |
| raw.orders / support / marketing | Joined customer IDs; cross-checked the customer export and request | 9 orders, tickets 30421 and 30422, 1 campaign row |

**Role assignment:** Owner decides and authorizes; DPO reviews legal basis/retention; Custodian (`shopfast_admin` database operator) executes SQL; Steward performs the system/file inventory and coordinates marketing-vendor removal. Names are not supplied and must be recorded before execution.

## 2. Inventory of her data (use lineage from CTP 3 + your inventory from the CM 2 lab)
| Where | What | Action: DELETE / ANONYMISE / KEEP | Legal reason if kept | Rows |
|---|---|---|---|---:|
| raw.customers | Two account profiles, including duplicate account | DELETE | — | 2 |
| raw.orders | Customer-linked orders/invoice records | KEEP, restrict access; expiry is 10 years from each order date | Statutory accounting/invoice retention as directed; latest order date 2026-10-20, so latest expiry 2036-10-20 | 9 |
| raw.order_items | Invoice line items linked by retained order IDs | KEEP, restrict access; same expiry as each order | Required invoice/accounting detail; latest expiry 2036-10-20 | 15 |
| raw.payments | Payment transaction records linked by retained order IDs | KEEP, restrict access; same expiry as each order | Required invoice/accounting evidence; latest expiry 2036-10-20 | 9 |
| raw.payments.card_last4 | Card suffixes on retained payment rows | ANONYMISE (clear the suffix) | Not required for invoice retention | 5 changed; 4 already blank |
| raw.support_tickets | Two ticket rows and all message/notes content | ANONYMISE: unlink customer ID; replace subject/message; clear notes | No support-content retention exception identified; retain only non-identifying audit metadata | 2 |
| raw.marketing_campaign_export | One campaign audience row | DELETE | Consent withdrawn and erasure requested; Owner/Steward must also remove from any live ESP audience | 1 |
| analytics.customers | Derived customer profiles | DELETE | Analytics copy is not a legal invoice record | 2 |
| analytics.orders | Derived orders linked to customer IDs | DELETE | Analytics copy is not a legal invoice record; raw invoice source remains restricted | 9 |
| CTP_3/shopfast_dbt/shopfast.duckdb — main.dim_customers | dbt customer dimension | DELETE | Derived analytics copy; no retention exception | 2 |
| CTP_3/shopfast_dbt/shopfast.duckdb — main.fct_orders | dbt order facts linked to customer IDs | DELETE | Derived analytics copy; no retention exception | 9 |
| CTP_3/shopfast.duckdb | No matching customer or email records found in inspected tables | No action identified | Recheck if the database is rebuilt or populated later | 0 found |
| shopfast-kit/data/customers.csv | Source customer rows, including duplicate account | DELETE | — | 2 |
| CTP_2/customers-cleaned.csv | Cleaned customer copy | DELETE | — | 2 |
| shopfast-kit/data/marketing_campaign_export.csv | Campaign audience row | DELETE | — | 1 |
| shopfast-kit/data/support_tickets.csv | Ticket text and notes | ANONYMISE, then rerun Presidio scan | — | 2 |
| shopfast-kit/data/payments.csv | Retained invoice/payment rows | KEEP; clear card_last4 for matching orders | Invoice retention; card suffix is not needed | 9 retained; 5 suffixes cleared |
| shopfast-kit/data/orders.csv and order_items.csv | Invoice/order and line-item records | KEEP, restrict access for 10 years from each order date | Statutory accounting/invoice retention as directed | 9 orders; 15 line items |
| CTP_4/pii_findings.csv | Presidio findings containing name, email, phone, address fragment, and birth date | DELETE those ticket findings; regenerate after source scrub | — | 6 findings |
| CTP_4/support_tickets_redacted.csv | Redacted tickets still linked by customer ID and with residual identifying text | ANONYMISE; regenerate after source scrub | — | 2 |
| CTP_4/erasure_request_10423.txt | Original request, including contact/address details | KEEP in restricted DSAR evidence storage; set expiry under the approved DSAR records schedule | Demonstrate request scope and accountability / legal-claims handling; DPO must approve the retention period | 1 document |
| CTP_4/erasure_runbook_template.md and erase_10423.sql | Case runbook and SQL file contain case/account references | KEEP restricted through execution and verification; remove the SQL file from general/shared locations afterward | Controlled execution evidence; not an operational customer dataset | 1 runbook and 1 SQL file |
| Backups and logs | No backup catalog or external processor logs inspected in this workspace | PENDING: Steward to inventory; apply normal expiry and prohibit restore without reapplying erasure | Disaster recovery retention only, under approved schedule; do not extend solely for this request | Unknown |

The numeric customer/order/ticket identifiers above are personal-data link keys while a mapping exists. `governance.erasure_log` must contain only timestamp, database role, action, relation, and count—no customer ID, email, name, or case reference. The runner prints only file names and counts for its file actions.

**Marketing follow-up:** remove the address from any live email-service-provider audience and suppress future promotional sends. If the provider requires a minimal do-not-contact record to honor the opt-out, the DPO must approve that separate restricted record and its retention; it is not permission to retain an active audience row.

## 3. Execution (SQL file name, date, who)
**Status: PARTIAL/UNCONFIRMED.** Earlier separate file/PostgreSQL commands may already have run; the earlier DuckDB attempt failed before its first DELETE. Check current counts and obtain DPO approval/Owner authorization before executing this file.

Run `erase_10423.sql` from `CTP_4` as `shopfast_admin`:

```powershell
Get-Content .\erase_10423.sql -Raw | docker exec -i shopfast-db psql -v ON_ERROR_STOP=1 -U shopfast_admin -d shopfast
```

The file applies PostgreSQL changes and audit entries in one transaction and prints count-only verification. It does not modify source CSV files or the separate DuckDB database; those remain Steward follow-up items and must not be represented as erased by this SQL. Record execution date/operator and inspect the marketing ESP and backup inventory before sending the customer response.

If analytics/dbt models are rebuilt later, rerun the approved erasure procedure and verify again; the raw order source is intentionally retained for invoice obligations.

## 4. Verification (queries proving nothing is left, Presidio re-scan)
The SQL file prints PostgreSQL zero/retained counts and the latest audit entries. The Steward must separately verify source CSV files and DuckDB, then rerun Presidio against the scrubbed ticket source. The scanner is a detector, not proof by itself. Recheck the live ESP and backup catalog manually.

## 5. Answer to the customer (5 lines: what was deleted, what is kept and why, until when)
**Draft — send only after execution and verification pass:**

Dear Camille,
We removed your customer accounts and active marketing entry, and erased the personal content in your support tickets.
We retained nine order records, their 15 line items, and nine payment records for the required 10-year invoice/accounting period; the latest is due to expire on 20 October 2036.
We cleared stored card suffixes and restricted access to retained transaction records.
We keep your request only as restricted compliance evidence under our approved records schedule; contact privacy@shopfast.example with questions.
