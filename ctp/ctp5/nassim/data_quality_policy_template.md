# ShopFast — Data Quality Policy (1 page)

**Version** 1.0 · **Owner** Chief Data Officer (CDO) · **Approved by** Data Council · **Review** every 12 months

## 1. Purpose
ShopFast data must be accurate, traceable and safe enough for decisions and customer operations. This policy exists because the cents incident showed that an undocumented unit change can silently corrupt reporting and downstream dashboards.

## 2. Scope
Year 1 applies to all **gold data products** and their required source feeds, including payments, orders, customers and product reporting. Silver and bronze datasets are covered where they feed gold datasets or contain PII. Historical archives are covered by the lifecycle rules below.

## 3. Principles (policy = WHAT, not HOW)
- Every gold data product has a named owner and steward.
- Data units, meanings and valid values are published before the data is consumed.
- Quality tests and access controls run before publication or change approval.
- A producer cannot silently break a data contract used by consumers.
- Incidents are classified quickly, communicated clearly and resolved with evidence.

## 4. Standards (measurable rules)
| Dimension | Standard | Threshold |
|---|---|---|
| Completeness | Mandatory fields are populated on every required gold record | ≥ 99% |
| Uniqueness | Primary keys are unique within their data product | 100% |
| Validity | Values use the contract's format, units and allowed values | ≥ 99.5% |
| Timeliness | Gold loads complete before the published SLA | ≥ 95% |

## 5. Roles (RACI)
| Activity | Owner | Steward | Custodian | Data Council |
|---|---|---|---|---|
| Define gold dataset requirements | A | R | C | C |
| Publish quality rules and contracts | C | R | R | I |
| Operate pipelines and automated tests | I | C | A/R | I |
| Approve breaking changes | C | C | I | A |
| Investigate incidents and corrective actions | A | R | R | I |

## 6. Incident handling
Severity follows the CTP 2 table. **SEV1** means incorrect financial or PII-exposing data: notify the CDO, owner and affected consumers immediately and begin mitigation within 15 minutes. **SEV2** means material reporting impact: acknowledge within 1 hour. **SEV3** means limited quality impact: acknowledge within 1 business day. A root-cause review and corrective owner/date are required before closure.

## 7. Procedures (HOW)
- Data contracts: `payments.yaml` and the CI workflow in `ci_example/`
- Quality suites and quarantine runbooks from CTP 2
- Lineage and catalog records from CTP 3
- RBAC, masking and retention evidence from CTP 4

## 8. Exceptions and review
The CDO grants exceptions for a maximum of 30 days. Each exception must name the owner, risk, compensating control and expiry date. The Data Council reviews the policy annually and after every SEV1 incident.
