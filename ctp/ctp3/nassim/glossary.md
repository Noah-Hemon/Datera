{% docs gross_revenue %}
**Gross revenue (EUR)** : total amount paid by the customer for an order, VAT included, shipping included, before refunds.
Owner: Head of Sales · Steward: Karim Benali · Status: approved (2026-11-10)
{% enddocs %}

{% docs net_revenue %}
**Net revenue (EUR)** : gross order value, including VAT and shipping, less refunds, excluding the current 20% VAT; rounded to two decimal places.

Formula: `round((gross order value in EUR - refunded value in EUR) / 1.20, 2)`. Payment amounts are already in EUR to two decimal places; do not divide them by 100.
Example: a 120 EUR order including VAT and shipping, less a 12 EUR refund, yields (120 - 12) / 1.20 = 90 EUR net revenue.
Owner: Paul Girard (Head of Finance) · Steward: Karim Benali (Analytics Engineer) · Status: approved · Decision date: 2026-11-30
{% enddocs %}

{% docs active_customer %}
**Active customer** : a customer account with at least one non-cancelled order in the rolling 12 months ending on the report date.

Formula: count distinct customer IDs with an order date on or after the report date minus 12 months and a status other than `cancelled`.
Example: as of 2026-11-30, an account with a non-cancelled order on 2026-05-01 is active; an account with only cancelled orders is not.
Sales may also use the same rule over a rolling 6-month window, clearly labeled as the Sales view; it does not replace the company definition.
Owner: Paul Girard (Head of Finance) · Steward: Karim Benali (Analytics Engineer) · Status: approved · Decision date: 2026-11-30
{% enddocs %}

{% docs churned_customer %}
**Churned customer** : a customer account with at least one prior non-cancelled order and no non-cancelled order in the rolling 12 months ending on the report date.

Formula: the customer has a prior non-cancelled order, and the date of their most recent non-cancelled order is earlier than the report date minus 12 months.
Example: as of 2026-11-30, a customer whose last non-cancelled order was on 2025-11-29 is churned.
Owner: Paul Girard (Head of Finance) · Steward: Karim Benali (Analytics Engineer) · Status: approved · Decision date: 2026-11-30
{% enddocs %}

{% docs customer %}
**Customer** : a ShopFast customer account identified by a unique `customer_id`; one person may hold multiple accounts.

Formula: one customer account per distinct `customer_id`.
Example: if one person has customer IDs 101 and 205, they count as two customer accounts.
Owner: Customer Operations · Steward: Data Governance · Status: approved · Decision date: 2026-11-30
{% enddocs %}

{% docs order %}
**Order** : one record per unique `order_id`, including orders later cancelled.

Formula: retain one source row per `order_id`; where duplicates exist, keep the row with the earliest `order_date`.
Example: if order 42 appears on 2026-05-03 and 2026-05-04, retain the 2026-05-03 row.
Owner: Sara Martin (Head of Sales) · Steward: Karim Benali (Analytics Engineer) · Status: approved · Decision date: 2026-11-30
{% enddocs %}
