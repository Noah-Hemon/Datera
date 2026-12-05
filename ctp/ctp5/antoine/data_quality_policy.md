# ShopFast — Data Quality Policy (1 page)

**Version** 1.0 · **Owner** Chief Data Officer (CDO) · **Approved by the Data Council on** 2 Dec 2026 · **Review** every 12 months (next: Dec 2027)

## 1. Purpose
In November 2026 the payment team started sending amounts in cents instead of euros. Nothing stopped the batch, and revenue in three Finance and Sales dashboards was 100× too high. This policy makes sure business-critical data has an owner, written rules and automatic tests, so this kind of change is caught before it reaches anyone.

## 2. Scope
**Year 1: gold data only.** That is the tables behind Finance and Sales reporting: `payments`, `orders`, `order_items`, `customers`, `products` and the dbt marts built on them. Silver/raw data, ad-hoc exports and notebooks are **out of scope** for now and will be considered at the 2027 review.

## 3. Principles (what, not how)
1. **Every gold dataset has a named owner** who answers for its quality.
2. **Meaning is written down:** each field has a description and a unit (EUR, not cents), published in a data contract.
3. **Data is tested before it is used:** a delivery that breaks its contract is quarantined and not loaded.
4. **Changes are agreed, not discovered:** a breaking change needs a new major version, a migration date and the consumers' approval.
5. **Quality is measured and visible:** scores are published monthly and fixed at the source, not patched downstream.

## 4. Standards (apply to every gold dataset)
| Dimension | Standard | Threshold |
|---|---|---|
| Completeness | Mandatory fields (`required: true` in the contract) are filled | ≥ 99 % of rows |
| Uniqueness | Primary keys are unique | 100 % |
| Validity | Values in the allowed list / range / format (ISO dates YYYY-MM-DD, ISO 4217 currency, amounts 0–2,000 EUR) | ≥ 99.5 % of rows; **0** on money fields |
| Timeliness | Gold data loaded on time (payments before 06:00 Europe/Paris) | ≥ 95 % of daily loads per month |

## 5. Roles (RACI)
| Activity | Owner | Steward | Custodian | Data Council |
|---|---|---|---|---|
| Define rules, thresholds and the contract | **A** | R | C | I |
| Implement tests and CI checks (GX, datacontract) | I | C | **A/R** | – |
| Fix bad data at the source | **A** | R | C | I |
| Monitor scores and raise incidents | I | **A/R** | R | I |
| Approve exceptions and breaking changes | R | C | I | **A** |

## 6. Incident handling
Severity follows the CTP 2 scorecard (`severity_high_medium_low` column):
- **High** (money, keys, legal data, e.g. the cents batch): owner and steward alerted at once, batch quarantined, fix or rollback **within 1 business day**, post-mortem within 5 days.
- **Medium:** ticket to the steward, fixed **within 5 business days**.
- **Low:** fixed in the next sprint.

## 7. Procedures (HOW, links)
- Data contracts and CI gate: [payments.yaml](payments.yaml), [ci_example/.github/workflows/data-contracts.yml](ci_example/.github/workflows/data-contracts.yml), [ci_example/CODEOWNERS](ci_example/CODEOWNERS)
- Quality suites and scorecard: [GX payments](../../ctp2/Antoine/gx_payments_starter.py), [GX orders](../../ctp2/Antoine/gx_orders_starter.py), [scorecard](../../ctp2/Antoine/quality_scorecard_template.csv)
- Governance KPIs: [governance_kpis.csv](governance_kpis.csv)

## 8. Exceptions and review
Only the **Data Council** can grant an exception, in writing, for at most **3 months**, with an owner and a fix date. Exceptions are listed in the monthly scorecard. The CDO reviews this policy every 12 months or after any High incident.
