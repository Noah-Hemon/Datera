# T9 - Data Retention & Lifecycle (ShopFast)

ShopFast keeps everything forever. This project defines a retention period per data category and
automates archiving, anonymisation or deletion on time, with proof that it was done.

**Success criteria (live demo):** clock +3 years → the right rows are purged or anonymised ·
a legal hold blocks a deletion · the evidence log is ready for an auditor.

## Roles

| Role | Person | Deliverable |
|---|---|---|
| Owner & Lead | Antoine | Retention schedule + legal-hold rule |
| Steward | Noah | Tables and columns mapped to retention categories |
| Custodian | Nassim | Lifecycle job with dry-run and execute modes |
| Quality & Privacy | Kevin | Anonymisation of kept analytics, evidence log, purge tests |
