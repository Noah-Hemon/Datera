# Reply to the payments team: shipping amounts in cents

1. Your PR is blocked: renaming `amount` to `amount_cents` is a breaking change (`datacontract breaking` gives 1 ERROR, exit code 1). The file also still says version 1.1.0 and its quality rules still query `amount`.
2. Step 1, v1.1.0 by 2026-12-15: keep `amount` in euros and add `amount_cents` as a new optional integer field (= amount x 100). This is not breaking, consumers see no change.
3. Step 2, until 2027-01-15: the data team moves `stg_payments` / `fct_orders` to `amount_cents / 100`, Finance and Sales check their reports. `amount` is marked deprecated in the contract with its end date.
4. Step 3, v2.0.0 on 2027-02-01: remove `amount`, make `amount_cents` required and move the amount quality rules to it (in cents). Approval needed from payments-team and finance-data (CODEOWNERS).
5. Until v2.0.0 is merged, any batch with `amount` in cents fails the contract test and is not loaded.
