The ShopFast payments source stores `amount` in EUR to two decimal places; the sample value 217.38 is EUR, not cents.
`stg_payments` preserves that EUR value, and `fct_orders` subtracts positive refunded EUR from the order total before excluding VAT.
Do not divide `amount` by 100; treating the existing EUR value as cents would understate refunds and overstate net revenue by 100x.
Warn Sara Martin (Sales) and Finance before any source-unit change, and add a reconciliation test between refunded payment events and `fct_orders.refunded_eur`.
Finance approves reported revenue; Sara Martin approves sales-facing outputs, with Data Science validating any churn-model inputs.