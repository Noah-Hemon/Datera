# Reply to the payments team: shipping cents safely

To: payments-team (Paul Girard, owner · Karim Benali, steward) · Cc: finance-data, data-platform · 2 Dec 2026

1. **Your PR is blocked, and that is expected.** `payments_contract_v2_PROPOSED.yaml` removes `amount`, which `datacontract breaking` reports as an ERROR (exit 1). The PR also calls itself 1.1.0 when it is a major change, makes `amount_cents` *required*, and its SQL rules still query `amount` with euro thresholds.
2. **v1.1.0, by 9 Dec 2026 (non-breaking):** keep `amount` in EUR and add `amount_cents` as a new **optional** integer, sent in every delivery next to `amount`, with a rule `amount_cents = ROUND(amount*100)`. Contract ready: `payments_v1_1_0_amount_cents.yaml` (CI green, breaking exit 0). Your export must already include the column when we merge, because the test step checks that it exists.
3. **Migration window, 9 Dec 2026 → 26 Feb 2027:** `amount` is marked DEPRECATED. fct_orders, the Finance monthly report and the Sales dashboard switch to `amount_cents`. Each consumer confirms in the PR. Finance's year-end close stays on euros.
4. **v2.0.0, 1 Mar 2027 (breaking):** remove `amount`, make `amount_cents` required, rescale the average rule to cents. Draft: `payments_v2_0_0_planned.yaml`. It merges only after `@shopfast/finance-data` approves (CODEOWNERS) and every consumer has migrated.
5. **Until then, never change the unit of an existing column.** Changing only the description passes `breaking`. Our SQL range and average rules would still reject the batch, but that costs you a failed delivery instead of a review.
