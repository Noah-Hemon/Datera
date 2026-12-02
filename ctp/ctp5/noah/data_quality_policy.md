# ShopFast — Data Quality Policy (1 page)

**Version** 0.1 · **Owner** CDO · **Approved by the Data Council on** pending · **Review** every 12 months

## 1. Purpose
Why this policy exists, in two sentences (link it to a real incident).

In November the payment team switched `amount` from euros to cents and all our tests still passed, so revenue in the Finance report and the Sales dashboard would have been 100x wrong. This policy makes sure gold data has an owner, written rules and automatic tests, so that kind of change is stopped before it reaches a report.

## 2. Scope
Which data is covered (tier gold / silver?), which is not.

Year 1: gold data only, i.e. the sources orders, order_items, payments and customers, the dbt models built on them (fct_orders, dim_customers) and the reports that use them (Sales dashboard, Finance monthly report, churn model).
Not covered yet: silver data, marketing exports, support tickets, one-off CSV extracts and notebooks.

## 3. Principles (policy = WHAT, not HOW)
- Every gold dataset has a named owner and a steward.
- Gold data is tested before it is used. A critical failure stops the load.
- A producer publishes a data contract and never ships a breaking change without a new major version agreed with the consumers.
- Quality is measured the same way everywhere and reported every month.
- Errors are fixed at the source, not only patched downstream.

## 4. Standards (measurable rules that apply everywhere)
| Dimension | Standard | Threshold |
|---|---|---|
| Completeness | Mandatory fields are filled (keys, dates, amounts) | >= 99% per column, 100% for keys and amounts |
| Uniqueness | Primary keys are unique (order_id, payment_id, customer_id) | 100% |
| Validity | Values follow the allowed list, format or range (ISO dates YYYY-MM-DD, ISO currency, amounts in EUR in the contract range) | >= 99%, 100% for amounts |
| Timeliness | Gold data is loaded before 06:00 Europe/Paris | >= 95% of daily loads per month |

## 5. Roles (RACI)
| Activity | Owner | Steward | Custodian | Data Council |
|---|---|---|---|---|
| Decide the threshold of a rule | A | R | C | I |
| Write the rule in plain words / in the contract | C | A/R | C | I |
| Code the test and run it nightly and in CI | I | C | A/R | I |
| Fix the source | A | R | I | I |
| Report the quality score monthly | I | A/R | C | I |

## 6. Incident handling
Severity levels, who is alerted, how fast (link to the CTP 2 severity table).

Same severity table as in CTP 2:
- Critical (duplicate key, amount x100, contract test fails): stop the load and keep yesterday's data. Custodian on call + owner, within 1 hour.
- High (orphan rows): load but quarantine the bad rows. Steward, next morning.
- Medium (bad spelling of a status): load, fix in the transform, log it. Steward, weekly report.
- Low (missing phone): load, count it in the scorecard. Monthly quality review.

## 7. Procedures (HOW — links)
Links to the runbooks, GX suites, contracts in Git.

- Data contracts: `contracts/payments.yaml`, checked in CI by `.github/workflows/data-contracts.yml` (lint, test, breaking)
- GX suites and scorecard: `orders_suite`, `smart_payments`, `quality_scorecard.csv` (CTP 2)
- dbt tests and `check_governance.py` (owner and description on every model) (CTP 3)
- `rbac.sql`, `test_access.py`, `erasure_runbook.md`, `retention_policy.md` (CTP 4)

## 8. Exceptions and review
Who can grant an exception, for how long.

The data owner asks, the Data Council decides. An exception lasts 3 months at most, has an end date and a fix plan, and is written in the exception register. No exception on critical rules (keys and amounts).
