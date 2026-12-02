# ShopFast — Data Retention Policy

**Version:** 1.0 draft  
**Owner:** Data Governance Lead  
**Approval:** DPO and Legal approval required before production enforcement  
**Review:** At least annually and when law, purpose, or systems change

## 1. Purpose and scope

This policy implements GDPR storage limitation (Article 5(1)(e)) across operational tables, exports, analytics, support tools, logs, backups, and managed endpoints. Retention starts only when the stated event occurs; a legal hold pauses deletion only for its documented scope. The periods below are proposed ShopFast schedules and must be confirmed by Legal/DPO against actual statutory and contractual duties.

## 2. Retention schedule

| Data category | Example tables | Retention period | Starts from | Legal or business reason | Action at the end |
|---|---|---|---|---|---|
| Customer account | `raw.customers` | While account is active; remove or anonymise within 3 years after last order/contact unless a valid exception applies | Last order or customer contact | Account service and limited post-service claims; keep only fields needed for an active purpose | Delete or irreversibly anonymise direct identifiers; keep only separately justified accounting references |
| Orders, invoices, order lines, and payments | `raw.orders`, `raw.order_items`, `raw.payments` | Required accounting fields: 10 years; `card_last4`: no longer than 13 months unless an approved dispute need applies | Close of the relevant financial year for accounting fields; payment date for card fragment | French Commercial Code Article L.123-22 accounting-document retention; minimise payment-card data and dispute exposure; Legal confirms the applicable records and clock | Restrict/archive accounting records, then securely delete; erase the card fragment separately at its deadline |
| Support tickets | `raw.support_tickets` | 3 years | Ticket closure | Handle follow-up complaints; internal schedule, not a universal statutory period | Delete text or retain only demonstrably anonymous aggregates |
| Marketing lists and exports | `raw.marketing_campaign_export` | Until consent withdrawal, or 3 years without contact; campaign working exports no more than 30 days | Withdrawal, last contact, or campaign completion | Consent and purpose limitation; prospect/customer contact rules subject to DPO validation | Delete promptly after withdrawal/expiry; remove campaign copies |
| Analytics aggregates | Approved marts | Review annually; retain only while useful | Creation and each annual review | Statistics and planning only if effectively anonymous (minimum group size k>=10 and no linkable identifiers) | Re-test anonymity; suppress small groups or delete |
| Logs and backups | Application/security logs; database backups | Logs: 6 months; backups: 35 days | Log event or backup date | Proportionate security investigation and disaster recovery | Purge automatically; restore procedure must reapply erasures and legal holds |

## 3. Legal hold

Only Legal or the DPO may approve a hold after documenting the dispute, audit, or lawful request and its basis. Record a case reference, systems/data scope, approving role, start date, review date, expiry/closure event, and the custodian responsible in a restricted `governance.legal_hold` register. Do not copy customer details into the hold register unless strictly required. The purge job checks active holds before deletion, skips only the approved records, logs the hold reference and skipped count, and retries when the hold expires. Review every 90 days; release promptly when the basis ends.

## 4. Roles (RACI)

| Activity | Data Owner | DPO / Legal | Data Custodian | Data Steward |
|---|---|---|---|---|
| Define category purpose and retention period | A/R | C | I | C |
| Approve legal basis, exceptions, and holds | C | A/R | I | I |
| Maintain inventory, owners, and lineage | A | C | C | R |
| Configure and run purge jobs | A | C | R | I |
| Reconcile results, exceptions, and evidence | A | C | R | R |

**R** = responsible, **A** = accountable, **C** = consulted, **I** = informed.

## 5. Evidence and operational controls

Each purge run records policy/version, table or system, action, execution time, operator/service role, rows affected, hold reference where applicable, and success/failure. The audit log must not contain names, email, phone, addresses, free text, or customer IDs. Failed runs alert the custodian and remain open until reconciled; do not report success based only on a scheduled job exit code. Reconcile retained-row counts, backup expiry, vendor deletion confirmations, and a sample of verification queries each quarter.
