# ShopFast — Data Retention Policy

**Version:** 1.0 · **Owner:** ShopFast DPO (privacy@shopfast.example) · **Approved by DPO on:** pending · **Review:** every 12 months

## 1. Purpose and scope
This policy applies the GDPR principle of **storage limitation** (art. 5.1.e): personal data is kept only as long as the purpose requires, then deleted, anonymised or archived. It also lets ShopFast prove it (art. 5.2) and answer erasure requests (art. 17) within one month.

It covers every system that holds personal data: the PostgreSQL schemas `raw`, `analytics` and `governance`, the dbt/DuckDB layer, CSV files and exports, OpenRefine projects, e-mail tools, logs and backups. Data belonging to a person who asked for erasure follows the erasure runbook, and the shorter period always wins unless a legal hold or a legal obligation applies.

**Rule for copies:** a copy (export, CSV, notebook, OpenRefine project) never lives longer than its source. Working copies are deleted when the analysis is finished, and at the latest **30 days** after they were made.

## 2. Retention schedule
| Data category | Example tables | Retention period | Starts from | Legal or business reason | Action at the end (delete / anonymise / archive) |
|---|---|---|---|---|---|
| Customer account | raw.customers, analytics.customers | Duration of the relationship, then 3 years | Last purchase or last login | Contract performance; commercial follow-up (CNIL guidance for customer files) | **Anonymise** (name, e-mail, phone, birth date, address emptied; row kept only if invoices need the key) |
| Orders & invoices | raw.orders, raw.order_items, raw.payments | **10 years** | Close of the financial year | Accounting obligation (Code de commerce L123-22), art. 17.3.b | **Archive** in a restricted finance area from year 1, then **delete**. `card_last4` deleted after 13 months |
| Support tickets | raw.support_tickets | 3 years | Ticket closure | Handling and follow-up of the request; limited by need | **Anonymise** free text (Presidio scan), keep the ticket shell for statistics |
| Marketing lists | raw.marketing_campaign_export, analytics.v_marketing_audience | Until consent is withdrawn, or 3 years without customer activity | Consent date / last activity | Consent (art. 6.1.a, CPCE L34-5) | **Delete**; keep only a keyed hash (HMAC) of the e-mail on the suppression list so the person is never mailed again |
| Analytics aggregates | marts (dbt), dashboards | No personal data: no limit. Row-level analytics copies follow the customer account line | Creation of the aggregate | Statistics, steering | Aggregates stay if groups have **at least 10 people** (k-anonymity); row-level copies are **deleted** with the account. Customer-level marts (dbt) are **rebuilt from the sources at every run**, so deletions propagate within 24 h |
| Logs & backups | PostgreSQL logs, `governance.erasure_log`, `pg_dump` / volume backups | Access and DB logs: 12 months. Backups: 35 days rotation. **Erasure log: 5 years** (proof only, no personal data) | Creation of the log or backup | Security (art. 32); accountability (art. 5.2); civil limitation period | **Delete** by automatic rotation. Backups are never restored without re-applying pending erasures from the erasure log |

## 3. Legal hold
Deletion is **suspended** for the data concerned when there is a dispute, a tax or accounting audit, a complaint to the CNIL, or a request from the police or a court.

- **Who can stop a deletion:** only the DPO, on written request from Legal, Finance or the competent authority.
- **How it is recorded:** one row per hold in `governance.legal_hold`: `hold_id`, `case_reference`, `scope` (tables and filter), `reason`, `requested_by`, `approved_by_dpo`, `start_date`, `review_date`, `end_date`, with **no personal data**. The purge job reads the register first and skips the data in scope. Every skip is written to the purge log with its `hold_id`.
- **Duration and release:** the hold is reviewed every 3 months. When it is lifted, the DPO records the end date and the normal deletion resumes at the next purge run.
- **Marketing:** a hold never blocks marketing suppression. Someone who objected is never mailed again, even if other data about them is on hold.
- **Erasure requests during a hold:** the data in scope is kept (art. 17.3.e, legal claims) and restricted. The customer is told what is kept and why.

## 4. Roles (RACI)
R = does the work · A = accountable (one per task) · C = consulted · I = informed

| Task | DPO | Head of Sales (Sara Martin) | Head of Finance (Paul Girard) | Data platform admin (custodian) | Analytics engineer (Karim Benali) |
|---|---|---|---|---|---|
| Define the schedule and the periods | **A / R** | C | C | I | C |
| Approve the policy | **A / R** | I | I | I | I |
| Run the purge job | I | I | I | **A / R** | C |
| Check the purge (monthly queries, Presidio re-scan) | **A** | I | I | C | **R** |
| Decide a legal hold | **A / R** | C | C | I | I |
| Answer an erasure request | **A** | R (customer data) | R (orders, payments) | R (execution) | R (inventory) |
| Review the policy every 12 months | **A / R** | C | C | C | C |

## 5. Evidence
What is logged to prove that the policy is applied:
- **Purge log:** each purge run writes to `governance.purge_log` (run date, executor role, table, rule applied, rows deleted / archived / anonymised, rows skipped because of a `hold_id`) with **no personal data**: counts and rule names only.
- **Erasure log:** `governance.erasure_log` holds one line per action on a data-subject request, under its request id (e.g. DSAR-2026-014).
- **Monthly check:** one query per category must show 0 rows older than its retention period, plus a Presidio scan of the free-text columns. The result is filed with the purge log.
- **Verification:** a verification query per category returns 0 expired rows; results are stored with the run. Free text is re-scanned with Presidio after each purge.
- **Access control:** `test_access.py` is run after each change to roles or views; "ALL TESTS PASS" is archived.
- **Legal holds:** the `governance.legal_hold` register, plus the DPO's written decision; skipped rows are traceable in the purge log.
- **Erasure requests:** one runbook per request (inventory, decisions, execution, verification, answer to the customer), kept 5 years.
- **Backups:** backup rotation configuration and a quarterly note confirming the 35-day expiry.
- **Policy review:** the version and approval date at the top of this file, kept in Git.