# Erasure runbook — DSAR-2026-014 (Camille Rousseau)

**Request received:** 1 December 2026  
**GDPR response deadline:** 1 January 2027  
**Decision owner:** Customer Data Owner  
**DPO informed:** 2 December 2026  
**Custodian:** Database Operations  
**Steward:** Data Governance Steward  
**Execution status:** SQL prepared; not executed because the local PostgreSQL container is stopped. Do not mark the request complete until the custodian runs and verifies it.

## 1. Identify the person (all accounts)

Search `raw.customers` by the normalized email in the request, then check linked IDs and spelling/case variants with the steward. The supplied ShopFast data contains accounts **10423** and **11233**. A search by `customer_id` finds two linked support tickets for 10423; verify the second account for tickets and exports during execution.

| System / table | How we searched | IDs found |
|---|---|---|
| `raw.customers` | `lower(trim(email))` equals the request email | 10423, 11233 |

## 2. Inventory and decisions

Counts below are from the supplied local CSV snapshots, not from a live database run. SQL must record the actual counts at execution.

| Where | What | Action | Legal reason if kept | Rows in supplied data |
|---|---|---|---|---:|
| `raw.customers` | Two accounts and profile fields | Remove direct identifiers and preferences; retain customer IDs only for accounting linkage | Retained IDs remain pseudonymous personal data, not anonymous data, and access must be restricted | 2 |
| `raw.orders` | Orders linked to both customer IDs | Keep restricted; retain only for statutory accounting period | French Commercial Code art. L.123-22: accounting books and supporting documents kept 10 years from financial-year end; confirm applicability with DPO | 9 |
| `raw.order_items` | Product lines for those orders | Keep restricted with accounting source record | Same statutory accounting purpose and period; do not reuse for profiling | 15 |
| `raw.payments` | Payment records linked through order IDs | Keep required accounting fields; erase `card_last4` | Retain only legally required accounting evidence; card fragment is not needed for that evidence | 9 |
| `raw.support_tickets` | Messages and notes linked by customer ID | Delete | No identified legal retention need; remove free text containing contact, address, and birth-date data | 2 |
| `raw.marketing_campaign_export` | Campaign row linked by customer ID/email | Delete and suppress future marketing | Consent withdrawn; no further promotional processing | 1 |
| `analytics.customers` / `analytics.orders` | Derived customer profile and order copy | Delete both derived copies | Derived analytical copy has no accounting retention need | 2 customer rows; 9 orders |
| CSVs, exports, OpenRefine projects | Local training copies / downstream exports | Locate with steward; remove matching rows or securely delete copies; regenerate sanitized outputs | No reason to retain a working copy after fulfilment | Inventory required at execution |
| dbt DuckDB file | Derived marts and local extracts | Rebuild from source after erasure; verify target IDs and text are absent | Derived analytics is not statutory accounting evidence | Inventory required at execution |
| Backups and logs | Backup snapshots and operational logs | Allow controlled backup expiry; prevent restoration of erased account data; purge logs on schedule | Security logs only for their documented retention; no identity in erasure audit log | Inventory and expiry date required |
| Email provider / laptops | Campaign tool, downloads, email attachments | Unsubscribe and delete at provider; search managed endpoints and purge copies | No continuing marketing purpose | Confirm with processor and device owners |

## 3. Execution

Use [`erase_10423.sql`](./erase_10423.sql) as `shopfast_admin` in one transaction. It discovers all account IDs by normalized email, aborts if none match, deletes marketing and ticket copies, removes direct account identifiers while retaining a restricted pseudonymous accounting key, deletes the analytics copies and card fragments, and logs counts without names, email, phone, address, or customer IDs.

Execution date/operator: **to be recorded by the custodian after the database run**. Obtain the actual SQL result and preserve it with the restricted request record.

## 4. Verification

Run all post-commit queries in `erase_10423.sql`. The direct-identifier, support-ticket, marketing, and derived-order counts must be zero. Confirm the audit log has one row for each action and contains no direct or indirect customer identifiers. Search each external system and the ticket text again; record results, backup expiry date, and any legal hold. The DB checks do not prove removal from files, backups, vendor tools, or laptops.

## 5. Answer to the customer

> We removed your marketing entry, support tickets, and direct account identifiers, and stopped promotional emails.  
> We found and handled both accounts linked to your email address.  
> We retained the minimum order, order-line, and payment accounting records required by law, with access restricted.  
> Those accounting records are scheduled for deletion after 10 years from the end of their relevant financial year.  
> We also instructed the relevant service owners to remove working copies and prevent erased data from returning from backups.

Send this confirmation only after the custodian has executed the SQL and the steward has checked the external copies. Replace the accounting end date with the calculated date for each record before sending.
