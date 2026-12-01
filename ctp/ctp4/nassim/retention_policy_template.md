# ShopFast — Data Retention Policy (draft)

**Version:** 0.1 · **Owner:** ShopFast Data Owner (name to record) · **Approved by DPO on:** Pending · **Review:** every 12 months

## 1. Purpose and scope
This draft implements GDPR art. 5(1)(e) storage limitation by keeping identifiable or pseudonymised personal data only while there is a documented purpose or legal obligation. It covers the raw PostgreSQL schema, analytics and dbt/DuckDB outputs, source and exported files, marketing processors, application/security logs, and backups. The periods below are proposed operating limits; the DPO and relevant business owner must approve them before adoption. A legal hold may pause a scheduled purge only under section 3.

## 2. Retention schedule
| Data category | Example tables | Retention period | Starts from | Legal or business reason | Action at the end (delete / anonymise / archive) |
|---|---|---|---|---|---|
| Customer account | raw.customers; customer exports and account-service systems | Active account; then 3 years from account closure or last service activity, whichever is later | Account closure or last service activity | Account and service delivery; limited period proposed for handling ordinary claims. Invoice records are governed separately. | Delete the account profile and exports; irreversibly anonymise any retained service metrics |
| Orders & invoices | raw.orders, raw.order_items, raw.payments; invoice archive | 10 years per the exercise rule; apply the legally confirmed start date and any longer mandatory local rule | Invoice issue date for this draft; Finance/DPO must confirm the statutory trigger | Accounting, tax and invoice obligations; retain only fields needed for the obligation and restrict access | Securely delete or irreversibly anonymise after the retention period and any hold expire |
| Support tickets | raw.support_tickets; support exports and approved ticketing provider | 3 years after ticket closure, proposed; legal holds and separately approved DSAR evidence are exceptions | Ticket closure | Resolve customer issues and establish, exercise or defend claims; the proposed period requires DPO approval | Delete message and notes; retain only irreversibly anonymised operational statistics if useful |
| Marketing lists | raw.marketing_campaign_export; campaign tools and email-service provider | While consent is valid, with a 3-year inactivity limit from last meaningful engagement or consent renewal, proposed; stop sending immediately on withdrawal | Consent withdrawal/expiry or last meaningful engagement, whichever occurs first | Consent-based direct marketing; honour withdrawal and prevent further promotional contact | Remove from active audiences and processors. Keep a minimal restricted suppression identifier only if DPO approves its necessity and period |
| Analytics aggregates | dbt marts, DuckDB files, analytics exports | Pseudonymised row-level data: 24 months from creation/refresh, proposed. Proven anonymous aggregates: review annually; may be retained while re-identification risk remains negligible | Row-level dataset creation or refresh; aggregate release date | Business analysis and service improvement; pseudonymised data remains personal data | Delete or irreversibly anonymise row-level data; delete aggregates if they no longer meet the documented anonymity test |
| Logs & backups | Application/security logs; governance.erasure_log; database backups and snapshots | Application/security logs: 12 months from event. Erasure audit metadata: 3 years from action. Backups: 35 days from creation, proposed operating limits | Log event, purge completion, or backup creation, respectively | Security and incident investigation, evidence of completed erasures, and disaster recovery | Delete expired logs; securely expire/overwrite backups. Reapply completed erasures before any backup is restored |

## 3. Legal hold
Only the accountable Data Owner may authorise a legal hold that pauses deletion, after written review by the DPO and Legal Counsel (where available). The DPO may request an immediate, time-limited pause while the Owner decides. A dispute, audit, or law-enforcement request is not by itself authority to retain everything; verify its legal validity, scope, and duration.

Record each hold in a restricted `governance.legal_hold_register` before the affected purge runs: hold reference, approver, legal basis, systems/categories in scope, start date, review date, expiry/release date, and the custodian notified. Do not copy unnecessary customer content into the register. The Steward tracks the review date; the Owner renews or releases the hold in writing. The Custodian suspends only the approved scope and resumes purge promptly on release. Keep hold records under the approved evidence schedule.

## 4. Roles (RACI)
R = Responsible, A = Accountable, C = Consulted, I = Informed.

| Activity | Owner | DPO | Custodian | Steward |
|---|---|---|---|---|
| Define retention periods and data scope | A | C | C | R |
| Review legal basis, exceptions, and holds | A | R | I | C |
| Approve this policy and changes | A | C | I | R |
| Schedule and run approved purge jobs | A | C | R | C |
| Reconcile inventory, verify results, and report exceptions | A | C | R | R |
| Authorise, review, and release a legal hold | A | C | R (pause/resume) | R (track/review date) |

## 5. Evidence
For each purge, retain a timestamp, operator role, target system/table or file, action, affected-row count, policy version, and verification result. `governance.erasure_log` must not contain names, emails, customer IDs, message text, or other direct identifiers. File and processor actions must be recorded in the restricted governance evidence register with counts only. Keep evidence for the period stated in section 2; restrict access and do not include raw values in command output or logs. Record exceptions, legal holds, backup expiry, and failed verification, and escalate them to the Owner and DPO before closing the task.
