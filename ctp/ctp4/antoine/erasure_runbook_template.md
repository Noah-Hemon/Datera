# Erasure runbook — request DSAR-2026-014 (customer 10423)

**Deadline:** one month from receipt (GDPR art. 12.3) → received 2026-12-01 → **2027-01-01**
**Owner of the decision:** Sara Martin (Head of Sales: customers, orders, support, marketing); Paul Girard (Head of Finance) decides for payments   **DPO informed on:** 2026-12-01 (privacy@shopfast.example)   **Executed by (custodian):** database administrator (`shopfast_admin`), 2026-12-01

| Role | Who | Responsibility in this request |
|---|---|---|
| Owner (decides) | Sara Martin, Head of Sales (customers, orders, support_tickets, marketing). Paul Girard, Head of Finance (payments) | Decides what is deleted, anonymised or kept, signs off the answer |
| DPO (legal check) | ShopFast DPO (privacy@shopfast.example) | Checks identity, the art. 17 exceptions (invoices kept 10 years), the deadline and the wording of the answer |
| Custodian (SQL) | Database administrator (`shopfast_admin`) | Runs the SQL and the files script, checks backups, proves nothing is left |
| Steward (inventory) | Karim Benali, Analytics Engineer | Lists every place her data lives (inventory, CTP 3 lineage), documents what was done, updates the RoPA |


## 1. Identify the person (all accounts!)
| System / table | How we searched | IDs found |
|---|---|---|
| raw.customers | `customer_id`, then `lower(trim(email))` from the request, then phone digits, then first name + last name + postal address | **10423** and **11233**: same e-mail, phone and address, name written differently, so **one person with 2 accounts** |
| raw.support_tickets | `customer_id IN (10423, 11233)` + regex on `message` / `agent_notes` for her e-mail, phone, full name, street | 2 tickets, all on her own accounts; none quote her under another customer |
| raw.marketing_campaign_export | `customer_id` + e-mail | 1 row |
| Files on disk | scan of the whole project folder for her e-mail, phone, full name and street | see section 2 |

Other customers share her surname (different people): they are **not** touched, and the scripts redact only her full name, never the surname alone.

## 2. Inventory of her data
**DPO decision, 2026-12-01**, taken with the owners (Sara Martin for customer, support and marketing data; Paul Girard for orders and payments).
Principle: art. 17 applies to everything **except** what a legal obligation forces us to keep (art. 17.3.b). What is kept is the minimum, restricted, and deleted at the end of its retention period.

| Where | What | Action: DELETE / ANONYMISE / KEEP | Legal reason if kept | Rows |
|---|---|---|---|---|
| raw.customers | 2 accounts: name, e-mail, phone, birth date, address, city, postal code, consent, tier | **ANONYMISE** (name → `ERASED`, all other fields emptied, consent = false). Row kept only as key for her invoices | Orders must stay linked to an account; no personal data remains in the row | 2 |
| raw.orders | her orders | **KEEP** | Accounting obligation, **10 years** from the close of the financial year (Code de commerce L123-22, art. 17.3.b) | 9 |
| raw.payments | her payments | **KEEP** amount, date, method, status. **ANONYMISE** `card_last4` | Same as orders. Card digits are not needed for accounting | 5 with card digits |
| raw.support_tickets | message, agent notes | **ANONYMISE** text in the database (`[ERASED]`); **DELETE** her tickets in the CSV | No obligation to keep them | 2 |
| raw.marketing_campaign_export | e-mail, first name, tier | **DELETE**, and add a keyed hash (HMAC) of her e-mail to `governance.marketing_suppression` | Only the hash is kept, to prove her objection is respected and block re-import (art. 21) | 1 |
| analytics.customers (+ views) | derived copy | **DELETE** (the views empty themselves) | — | 2 |
| CSV files `shopfast-kit/data` | customers, support_tickets, marketing export, payments | Same decisions as the database (see `erasure_files_report.txt`) | — | 2 / 2 / 1 / 5 |
| Generated files | `customers_clean.csv`, `pii_findings*.csv`, `support_tickets_redacted.csv` | **ANONYMISE / DELETE** (regenerate from cleaned sources if needed) | — | 2 + files |
| dbt DuckDB file, OpenRefine projects | derived copies and undo history | **DELETE** the DuckDB file (regenerate with `dbt build`); delete OpenRefine projects | — | file |
| Backups and logs | `pg_dump` / Docker volume, DB logs, `privacy@` mailbox | **KEEP until normal expiry, "beyond use"**: never restored without re-applying this erasure | Cannot be edited technically; deleted by the normal rotation. **Delay: to confirm** | n/a |
| `erasure_request_10423.txt`, this runbook, DSAR notebook | proof of the request and of what was done | **KEEP** | Accountability (art. 5.2), until 5 years after closure | 3 files |

**Not covered by the invoice exception:** e-mail, phone, birth date, marketing consent, loyalty tier, support messages, card digits. None of these appear on an invoice, so none can be kept "for accounting".

## 3. Execution (SQL file name, date, who)
| What | File | When | Who | Result |
|---|---|---|---|---|
| Database erasure, one transaction, no personal data in the log | `erase_10423.sql` | 2026-12-01 | Custodian (database administrator, `shopfast_admin`) | actions recorded in `governance.erasure_log`, request DSAR-2026-014 |
| Dry run before execution | same file, ending in `ROLLBACK` | 2026-12-01 | Custodian | same counts, nothing committed |
| Card digits removed on her payments | notebook, section 3 | 2026-12-01 | Custodian | logged in `governance.erasure_log` |
| Files | `python erase_files_10423.py --apply --presidio` | 2026-12-01 | Custodian | report: `erasure_files_report.txt` (counts and file names only) |
| Manual | `customers_clean.csv` anonymised, `pii_findings_tuned.csv` deleted, DuckDB file deleted or regenerated, OpenRefine project deleted | 2026-12-01 | Custodian + Steward | see verification |

## 4. Verification (queries proving nothing is left, Presidio re-scan)
Full output in `CTP4_ex4_erasure.ipynb`, section 4.

| Check | Result |
|---|---|
| V1. Identifying data left in raw.customers, analytics.customers, marketing export, her tickets (by ID **and** by e-mail) | **0 everywhere: PASS** |
| V2. Kept on purpose: her orders and payments (card digits removed) | 9 orders; 0 card digits left |
| V3. Suppression list contains only a keyed hash, no readable e-mail | **PASS** |
| V4. `governance.erasure_log` contains no ID, name, e-mail, phone or street | **PASS** |
| V5. Access policy still holds (`test_access.py`) | ALL TESTS PASS |
| V6. Presidio re-scan of the remaining tickets (her e-mail, phone, full name) | **0 findings** |
| V7. Leftover scan of the project folder | only `erasure_request_10423.txt` and the notebook remain (kept on purpose, see section 2) |

## 5. Answer to the customer (5 lines: what was deleted, what is kept and why, until when)
> **Send only once the backup delay is confirmed.**

Hello Camille,

1. We received your erasure request on 1 December 2026 (ref. DSAR-2026-014) and processed it for both accounts we found under your name.
2. **Deleted or anonymised:** your account profile (name, e-mail, phone, date of birth, address), your messages to customer service, your marketing data and your payment card digits.
3. **Marketing stopped:** your e-mail address is on our do-not-contact list, stored only as an irreversible code, so you will receive no more promotional e-mails.
4. **Kept:** your order and payment records, because French law requires accounting records to be kept for 10 years (Code de commerce L123-22, GDPR art. 17(3)(b)). They are restricted, used for nothing else, and deleted at the end of that period (2035 for 2025 orders, 2036 for 2026 orders).
5. Backup copies are erased automatically within [__ days, to confirm]. For any question, contact privacy@shopfast.example; you may also lodge a complaint with the CNIL (www.cnil.fr).