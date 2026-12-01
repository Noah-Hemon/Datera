# ShopFast — Data Retention Policy (draft)

**Version:** 0.1 · **Owner:** Sara Martin (Head of Sales) for customer, support and marketing data; Paul Girard (Head of Finance) for orders, payments and invoices · **Approved by DPO on:** pending · **Review:** every 12 months

## 1. Purpose and scope
Why this policy exists (GDPR art. 5.1.e "storage limitation") and which systems it covers.

Personal data must not be kept longer than its purpose requires (GDPR art. 5(1)(e)). This policy sets **one retention period per data category**, the event that starts the clock, and what happens at the end. It is what the purge job implements and what we tell customers (as in the answer to erasure request DSAR-2026-014).

**Covered:** PostgreSQL `raw`, `analytics`, `finance_archive` and `governance` schemas; the dbt DuckDB file and its marts; CSV extracts and exports (`shopfast-kit/data`, team folders); OpenRefine projects; database backups and logs.
**Rule for copies:** a copy (export, CSV, notebook, OpenRefine project) never lives longer than its source. Working copies are deleted once the analysis is finished, and at the latest **30 days** after they were made.

## 2. Retention schedule
| Data category | Example tables | Retention period | Starts from | Legal or business reason | Action at the end (delete / anonymise / archive) |
|---|---|---|---|---|---|
| Customer account | raw.customers | **3 years** | Customer's last activity (last order, login or contact) | Customer relationship and prospecting to existing customers: CNIL standard for customer management (relationship + 3 years) | **Delete** the account. If invoices still exist, name + billing address move to `finance_archive.invoice_customers` (see next line). Earlier on an erasure request (art. 17) |
| Orders & invoices | raw.orders, raw.order_items, raw.payments | **10 years** (in raw: 3 years, then archive) | End of the financial year of the order | Accounting records 10 years (Code de commerce L123-22), art. 17(3)(b). Active use for returns and the 2-year legal guarantee, hence 3 years in raw | **Archive** to `finance_archive` after 3 years (Finance and auditor only), then **delete** at 10 years. `card_last4` **anonymised** (NULL) 13 months after payment (end of the chargeback window): not needed for accounting |
| Support tickets | raw.support_tickets | **3 years** | Ticket closure | After-sales service and defence in case of a customer dispute | **Delete**. Card numbers / IBANs typed in free text are **redacted at once** (Presidio scan at intake); analytics only use the redacted copy, which follows the same 3 years |
| Marketing lists | raw.marketing_campaign_export | **3 years**, or **immediately** on withdrawal / objection | Last contact from the customer (click, order, reply) | Consent (art. 6(1)(a), CPCE L34-5); CNIL: prospects kept 3 years after the last contact | **Delete** from the list. Withdrawals go on `governance.marketing_suppression` (keyed hash of the email, no readable email), kept as long as the person could be re-imported, reviewed every 3 years |
| Analytics aggregates | marts | **No limit** if anonymous; otherwise same as source | Creation of the aggregate | Business reporting. Anonymous aggregates are outside GDPR | Aggregates must be **anonymous** (no customer_id, every group k ≥ 5) to be kept. Customer-level marts (`dim_customers`, `fct_orders`) are **rebuilt from the sources at every dbt run**, so deletions propagate within 24 h |
| Logs & backups | DB backups, PostgreSQL logs, `governance.erasure_log` | Backups **30 days** (rolling); technical / access logs **12 months**; erasure log and DSAR file **5 years** | Backup date; log entry date; request closure | Backups: disaster recovery. Logs: security investigation (CNIL: 6 months to 1 year). Erasure log: proof of compliance (art. 5(2)), civil limitation period 5 years (Code civil art. 2224) | Backups **overwritten** by rotation and never restored without re-applying erasures from `governance.erasure_log`. Logs **deleted**. Erasure log holds no personal data |

## 3. Legal hold
When deletion is suspended (dispute, audit, police request) and who decides.

**When:** a dispute or litigation with a customer, a tax or accounting audit, a request from a court or the police, or a regulator (CNIL) investigation. A business wish ("it might be useful") is **never** a reason.

**Who can stop a deletion:**
- **Requests** a hold: the data owner (Sales or Finance), or Legal when a case or official request arrives.
- **Approves** it: **the DPO**, alone. No hold without DPO approval.
- **Applies** it: the custodian, in the database.

**How it is recorded:** one row per hold in `governance.legal_hold`:
`hold_id`, `case_reference` (e.g. tax audit 2027-03, no personal data), `scope` (tables + filter, e.g. orders of financial year 2025), `reason`, `requested_by`, `approved_by_dpo`, `start_date`, `review_date` (**every 6 months**), `end_date`.
- The purge job reads `governance.legal_hold` first and **skips** the rows in scope. Every skip is written to the purge log with the `hold_id`.
- Data under hold is restricted to the people working on the case.
- When the case ends, the DPO sets `end_date`. Data whose retention has already expired is deleted **at the next purge run**.
- A hold never blocks marketing suppression: someone who objected is never mailed again, even if their data is on hold.

## 4. Roles (RACI)
Who defines, who approves, who runs the purge job, who checks.

R = Responsible (does it) · A = Accountable (decides, signs) · C = Consulted · I = Informed

| Activity | Data owners  | DPO | Steward  | Custodian (DB admin) |
|---|---|---|---|---|
| Define retention periods per category | **A** | C | **R** (drafts, maps tables) | C (feasibility) |
| Approve the policy and its yearly review | C | **A / R** | I | I |
| Build and maintain the purge job (SQL, schedule, dbt) | I | I | C | **A / R** |
| Run the purge (monthly) | I | I | I | **A / R** |
| Check the purge worked (counts, sample queries, Presidio scan of free text) | I | **A** | **R** | C |
| Place / lift a legal hold | C (request) | **A** | I | **R** (applies it) |
| Update the RoPA, data dictionary and this policy | C | **A** | **R** | I |

## 5. Evidence
What is logged to prove that the policy is applied.

- **Purge log** (`governance.purge_log`, same design as `governance.erasure_log`): run date, who, table, rule applied, rows deleted / archived / anonymised, rows skipped because of a `hold_id`. **No personal data**: counts and rule names only.
- **Erasure log** (`governance.erasure_log`): one line per action on a data-subject request, under its request id (e.g. DSAR-2026-014).
- **Legal hold register** (`governance.legal_hold`): every hold with DPO approval and dates.
- **Monthly check by the steward:** a query per category showing 0 rows older than its retention period, plus a Presidio scan of the free-text columns. Result filed with the purge log.
- **Yearly review** of this policy by the DPO, recorded in the version line above.
