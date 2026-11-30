{% docs gross_revenue %}
**Gross revenue (EUR)** — total amount paid by the customer for an order, VAT included, shipping included, before refunds.
Owner: Head of Sales · Steward: Karim Benali · Status: approved (2026-11-10)
{% enddocs %}

{% docs net_revenue %}
**Net revenue (EUR)** — money earned from orders after refunds, **excluding VAT** (÷ 1.20), shipping fees included.
Formula: `(gross_revenue - refunds) / 1.20`. Example: EUR 120 paid, no refund → EUR 100.
Sales commissions use *net sales incl. VAT* (`gross_revenue - refunds`), which is not revenue.
Owner: Paul Girard (Head of Finance) · Steward: Karim Benali · Status: approved (2026-11-25)
{% enddocs %}

{% docs active_customer %}
**Active customer** — a customer with at least one **non-cancelled** order in the **last 12 months**.
Example: last non-cancelled order on 2026-03-10 → active on 2026-11-25.
Need the 6-month view for campaigns? Use *recently active customer (6 months)*, a subset of this term.
Owner: Paul Girard (Head of Finance) · Steward: Karim Benali · Status: approved (2026-11-25)
{% enddocs %}

{% docs churned_customer %}
**Churned customer** — a customer who has ordered before but has **no non-cancelled order in the last 12 months**.
Example: last non-cancelled order on 2025-09-01 → churned on 2026-11-25. A customer who never ordered is not churned.
Owner: Paul Girard (Head of Finance) · Steward: Karim Benali · Status: approved (2026-11-25)
{% enddocs %}

{% docs customer %}
**Customer** — a person or company with a ShopFast account, identified by `customer_id`, whether or not they have ordered.
One row per customer in `dim_customers`. A customer is not necessarily an *active customer*.
Owner: Sara Martin (Head of Sales) · Steward: Karim Benali · Status: approved (2026-11-25)
{% enddocs %}

{% docs order %}
**Order** — a request by a customer to buy one or more products, identified by `order_id` and carrying a status.
One row per order in `fct_orders`. A cancelled order is still an order, but it is never counted as a purchase.
Owner: Sara Martin (Head of Sales) · Steward: Karim Benali · Status: approved (2026-11-25)
{% enddocs %}