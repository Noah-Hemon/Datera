# Erasure runbook — request DSAR-2026-014 (Camille Rousseau)

**Deadline:** one month from receipt (GDPR art. 12.3) → received 2026-12-01 → **2027-01-01**
**Owner of the decision:** Sara Martin (Head of Sales, owner of customer, order, support and marketing data); Paul Girard (Head of Finance) decides for payments   **DPO informed on:** 2026-12-01 (DPO, privacy@shopfast.example)   **Executed by (custodian):** database administrator (shopfast_admin account, data platform team)

| Role | Who | Responsibility in this request |
|---|---|---|
| Owner (decides) | Sara Martin, Head of Sales (customers, orders, support_tickets, marketing). Paul Girard, Head of Finance (payments) | Decides what is deleted, anonymised or kept, signs off the answer |
| DPO (legal check) | ShopFast DPO (privacy@shopfast.example) | Checks identity, art. 17 exceptions (e.g. invoices kept 10 years for accounting), the deadline and the wording of the answer |
| Custodian (SQL) | Database administrator (shopfast_admin) | Finds all her accounts, runs the DELETE/anonymise SQL in raw, analytics, dbt and exports, checks backups, proves nothing is left |
| Steward (inventory) | Karim Benali, Analytics Engineer | Lists every place her data lives (inventory, CTP3 lineage), updates the ROPA and documents what was done |

## 1. Identify the person (all accounts!)
| System / table | How we searched | IDs found |
|---|---|---|
| raw.customers | `customer_id = '10423'` (ID in the request file name), then `lower(trim(email)) = 'camille.rousseau@orange.fr'`, then phone digits ending `612489327`, then name + address `14 rue Paul Bert, 69003 Lyon` | **10423** (signup 2022-05-17) and **11233** (signup 2025-06-20, written `camille ROUSSEAU`): same email, phone, birth date and address, so one person with 2 accounts |
| raw.support_tickets | `customer_id IN (10423, 11233)` + regex on `message`/`agent_notes` for her name, email, phone, street | 10423 only (tickets 30421, 30422). No ticket mentions her under another customer_id |
| raw.marketing_campaign_export | `customer_id IN (...)` + email | 10423 (campaign spring_2026) |
| Files on disk | `grep` for her email and phone, and for the two IDs, across the project folders, the dbt DuckDB file and the OpenRefine workspace | See section 2 |

> ⚠️ **Ticket 30421 (2026-10-02, subject "Delete my account")** is an earlier erasure request that was never handled. The one-month deadline arguably ran from **2026-10-02 → 2026-11-02 and is already missed**. The DPO must be told, and the deadline above treated as "as soon as possible", not 2027-01-01. She also asked to stop marketing, and she is still in `v_marketing_audience` (consent = true).

## 2. Inventory of her data (use lineage from CTP 3 + your inventory from the CM 2 lab)
**DPO decision, 2026-12-01**, taken with the owners (Sara Martin for customer, support and marketing data; Paul Girard for orders and payments).
Principle: Art. 17 applies to everything **except** what a legal obligation forces ShopFast to keep (Art. 17(3)(b)). What is kept is reduced to the minimum, moved out of everyday systems, and deleted at the end of its retention period.

| Where | What | Action: DELETE / ANONYMISE / KEEP | Legal reason if kept | Rows |
|---|---|---|---|---|
| raw.customers | 2 accounts: name, email, phone, birth date, address, city, postal code, consent, loyalty tier | **DELETE** both accounts. Two narrow exceptions are moved out of the table first: **(a)** name + billing address, as printed on her invoices, go to the finance archive with the orders; **(b)** a hash of her email goes on the marketing suppression list. Email, phone, birth date, consent and tier are deleted | (a) The invoice must state the customer's name and address (CGI art. 242 nonies A) and is kept 10 years (below). (b) Proves her objection is respected and blocks re-import or re-mailing (Art. 21, CNIL opposition list) | 2 |
| raw.orders | 9 orders (7 on 10423, 2 on 11233), 2025-02-15 → 2026-10-20, €2,068.03 total | **KEEP** in a restricted finance archive (Finance and the auditor only, no analytics or marketing access). Delete them from raw once archived | **Accounting obligation: 10 years** from the close of the financial year (Code de commerce L123-22, Art. 17(3)(b)). Orders from 2025 kept until **31/12/2035**, from 2026 until **31/12/2036**, then deleted | 9 |
| raw.order_items | Lines of those 9 orders | **KEEP** with the orders | Same as raw.orders: they are the invoice lines | 15 |
| raw.payments | 9 payments, 5 with `card_last4` | **KEEP** amount, date, method and status in the finance archive. **ANONYMISE** `card_last4` (set to NULL) | Same as raw.orders. `card_last4` isn't needed for accounting; any chargeback is handled by the payment provider (its own record) | 9 (5 card) |
| raw.support_tickets | 30421 (deletion request: name, email, phone), 30422 (address, and birth date in agent_notes) | **DELETE** both tickets. Record the request (date, scope, decisions, answer) in the DSAR log instead | No obligation to keep tickets. The DSAR log is the proof (Art. 5(2) accountability), including the late first request of 2026-10-02 | 2 |
| raw.marketing_campaign_export | 10423: email, first name, tier, campaign spring_2026 | **DELETE**, and add her to the suppression list **today**, ahead of the rest | She objects to marketing (Art. 21(3)): this takes effect immediately | 1 |
| analytics.customers | 2 accounts | **DELETE** (re-run `00_setup_analytics.sql` after raw is cleaned) | — | 2 |
| analytics.orders | 9 orders | **DELETE** (the legal copy is the finance archive, not analytics) | Revenue totals change by €2,068.03. Accepted, because aggregates are recomputed from the archive if Finance needs them | 9 |
| analytics views | `v_customers_masked`, `v_marketing_audience`, `v_ds_churn_features` | **Nothing to run**: they empty themselves once analytics.customers is cleaned. Check after deletion | — | 0 stored |
| dbt DuckDB `shopfast.duckdb` | `dim_customers` (2), `fct_orders` (9) | **DELETE**: re-run `dbt build` on the cleaned sources | — | 2 + 9 |
| CSV source files `shopfast-kit/data/` | customers (2), orders (9), order_items (15), payments (9), support_tickets (2), marketing export (1) | **DELETE** her rows. Orders, order lines and payments survive only in the finance archive | Same as raw | see raw |
| CTP outputs | `customers_clean.csv` (2), `pii_findings*.csv` (her email and phone), `support_tickets_redacted.csv` (2) | **DELETE**: regenerate from the cleaned sources | Working copies, no legal need | ~8 |
| OpenRefine project "customers csv" | Full copy plus undo history | **DELETE the whole project** | Its undo history would bring the data back | 2 + history |
| Backups and logs | PostgreSQL Docker volume / `pg_dump` files, Postgres logs, `privacy@` mailbox | **KEEP until normal expiry, "beyond use"**: no restore without re-applying this erasure from the DSAR log. Her emails move to the DSAR file, then leave the mailbox | Erasing data inside backups isn't technically feasible. The data is kept out of use until the rotation deletes it (CNIL/EDPB practice). **Retention: to confirm with infra** | ? |
| DSAR log + this runbook | Her name, the request(s), what was done | **KEEP** | Accountability (Art. 5(2)) and defence against a complaint: 5 years after closure (limitation period, Code civil art. 2224) | 1 |

**What is NOT covered by the invoice exception:** her email, phone, birth date, marketing consent, loyalty tier, support messages and card digits. None of these appear on an invoice, so none of them can be kept "for accounting".

## 3. Execution (SQL file name, date, who)
| What | File | When | Who | Result |
|---|---|---|---|---|
| Database erasure (one transaction) | `04_CTP4/erase_10423.sql` | 2026-12-01 09:40:29 UTC | shopfast_admin (custodian) | 15 log lines in `governance.erasure_log`, request DSAR-2026-014: 2 accounts identified, 1 suppression entry, 35 rows archived (9 orders, 15 lines, 9 payments without card digits, 2 invoice identities), 49 rows deleted, final check 0 left |
| Dry run before execution | same file, COMMIT → ROLLBACK | 2026-12-01 | custodian | Same counts, nothing committed |
| **Still to do** (outside the database) | — | — | custodian + steward | Remove her rows from `shopfast-kit/data/*.csv` (the Presidio baseline below shows the CSV still holds her tickets), re-run `dbt build` (DuckDB `dim_customers`, `fct_orders`), regenerate `customers_clean.csv`, `pii_findings*.csv`, delete the OpenRefine project, confirm backup expiry with infra |
| Her 2 tickets removed from `04_CTP4/support_tickets_redacted.csv` | — | 2026-12-01 | steward | 422 → 420 tickets; no trace of her name, email, street or postcode left |

## 4. Verification (queries proving nothing is left, Presidio re-scan)
**SQL** (`04_CTP4/verify_erasure_10423.sql`, searches by both IDs **and** email):

| Check | Result |
|---|---|
| V1. Rows left in raw.customers, orders, order_items, payments, support_tickets (ID or text), marketing export, analytics.customers / orders, v_marketing_audience, v_customers_masked | **0 everywhere: PASS** |
| V2. Kept in finance_archive | invoice_customers 2, orders 9, order_items 15, payments 9, retained until 31/12/2035 (2025 orders) and 31/12/2036 (2026 orders) |
| V3. Archive has no email / phone / birth_date / card_last4 / consent column | **PASS** |
| V4. Her keyed hash is on the suppression list; no readable email in it | **PASS / PASS** |
| V5. erasure_log contains no ID, name, email, phone or street | **PASS** |
| V6. ana, mkt, ds, sup_fr cannot reach finance_archive or governance | **PASS (4/4)** |

**Presidio re-scan** (`04_CTP4/verify_erasure_presidio.py`, same entities as TODO 4, identifiers read from the request file):

| Source | Tickets | Presidio findings on her (email, name) | Plain search (email / last name / street) | Result |
|---|---|---|---|---|
| Source CSV `support_tickets.csv` (baseline) | 422 | 4 | 2 tickets | DATA STILL PRESENT → CSV to clean (section 3) |
| Database `raw.support_tickets` (after) | 420 | **0** | **0** | **NOTHING LEFT** |

## 5. Answer to the customer (5 lines: what was deleted, what is kept and why, until when)
> **Send only once the "still to do" items of section 3 are done and the backup period is confirmed.**

**Deleted:** both of your customer accounts (email, phone, date of birth, address, loyalty status), your messages to customer service and your marketing data. Your payment card digits were also removed.
**Marketing stopped:** your email address is on our do-not-contact list, stored only as an irreversible code, so you will receive no more promotional emails.
**Kept:** the invoices of your 9 orders (order details, amounts, name and billing address) in a restricted archive, because French law requires accounting records to be kept for 10 years (Code de commerce L123-22, GDPR art. 17(3)(b)).
**Until when:** the invoices are deleted on 31/12/2035 (2025 orders) and 31/12/2036 (2026 orders).
Backup copies are erased automatically within [__ days, to confirm with infra]. For any question, contact our DPO at privacy@shopfast.example; you may also lodge a complaint with the CNIL (www.cnil.fr).
