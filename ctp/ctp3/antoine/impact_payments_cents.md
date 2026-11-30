# Impact Analysis: Switching Payments to Cents

## 1. What could go wrong

The change would affect the full chain:

`source payments` → `stg_payments` → `fct_orders` → `dim_customers`

It would also affect three downstream users:

- `sales_dashboard`
- `finance_monthly_revenue_report`
- `churn_prediction_model`

If we switch to cents without updating these models, payment amounts will be 100 times too high. Nothing would necessarily fail, because the current tests only check that `fct_orders.order_id` is unique and not null. They do not check the amounts themselves.

## 2. Who needs to know

- **Sara Martin:** sales dashboard and churn model
- **Paul Girard:** monthly finance report
- **Karim Benali:** responsible for the affected models

## 3. Test to add

Add a range test on `stg_payments.amount`, for example between 0 and 10,000 EUR.

This should catch values in cents before they make it into the marts and cause `dbt build` to fail.

## 4. How to roll it out safely

Changing the unit would break existing users, so we should avoid replacing `amount` straight away.

Instead:

1. Add a new `amount_cents` column alongside `amount`.
2. Give downstream teams time to update their models.
3. Remove the old `amount` column on an agreed date.

Also document the unit in `_staging.yml` as **"EUR, 2 decimals"**.

## 5. Approval and rollout

Paul Girard should approve the change, since he owns net revenue and payment amounts. Karim Benali should check the lineage first.

The payments team should only deploy once both have signed off and the teams have had one week's notice.