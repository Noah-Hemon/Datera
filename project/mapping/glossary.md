# Glossary - data retention

**Retention period**: how long a kind of data is kept, counted from a start event, before it is deleted, archived or anonymised.
Example: a support ticket is kept 3 years after it was created; a ticket created on 2026-03-10 can be deleted after 2029-03-10.
Owner: DPO · Steward: Noah · Status: proposed (2026-12-01)

**Legal hold**: an order to stop deleting or archiving some data because of a dispute, an audit or a request from the authorities. It overrides the retention period until it is lifted.
Example: hold H-001 on a customer in a payment dispute: the job skips that customer and its orders, and writes H-001 in the log.
A hold never stops marketing suppression: someone who refused marketing is never emailed again.
Owner: DPO · Steward: Noah · Status: proposed (2026-12-01)

**Archive**: moving data out of the everyday tables into `finance_archive`, which only Finance and the auditor can read, because the law says it must be kept longer.
Example: a 2025 order leaves `raw.orders` after 31 Dec 2028 and stays in `finance_archive.orders` until 31 Dec 2035 (10 years for accounting).
Archiving is not keeping everything: columns the law does not need (like `card_last4`) are not copied.
Owner: Antoine (Owner & Lead) · Steward: Noah · Status: proposed (2026-12-01)

**Anonymisation**: changing data so that nobody can find the person behind it anymore, even by crossing it with other data. Anonymous data is outside GDPR and can be kept without limit.
Example: `analytics.sales_monthly_anon` keeps sales per month and country, with no customer id and at least 5 different customers in each group.
Setting one column to NULL (like `card_last4` after 13 months) removes that piece of data but does not make the rest of the row anonymous.
Owner: DPO · Steward: Noah · Status: proposed (2026-12-01)

**Dry-run**: running the lifecycle job in simulation: it computes and logs what it would delete, archive or anonymise, then cancels everything, so the data does not change.
Example: `--mode dry-run --as-of 2029-12-01` reports 1,228 customers to delete, and the customers table still has all its rows afterwards.
The real run is `--mode execute`, done only after the dry-run report was checked.
Owner: Custodian (Nassim) · Steward: Noah · Status: proposed (2026-12-01)
