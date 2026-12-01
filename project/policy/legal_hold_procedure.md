# ShopFast — Legal Hold Procedure

**Version:** 1.0 (2026-12-01) · **Owner & Lead:** Antoine · **Approved by DPO on:** pending

A legal hold **suspends** the retention schedule for specific data, because the data may be needed as evidence. It overrides the [retention schedule](retention_schedule.md) for as long as it is active.

## 1. When a hold is allowed

Only for:
- a dispute or litigation with a customer;
- a tax or accounting audit;
- a request from a court or the police;
- an investigation by a regulator (CNIL).

"It might be useful one day" is **never** a reason.

## 2. Who does what

| Step | Who |
|---|---|
| **Requests** the hold | The Owner & Lead (data owner) or Legal |
| **Approves** it | **The DPO, alone.** No hold without DPO approval (`approved_by_dpo` is mandatory) |
| **Applies** it in the database | The Custodian, with `db/legal_hold_examples.sql` |
| **Tracks** the review date | The Owner & Lead |

## 3. Scope

| `scope_type` | `scope_value` | What is protected |
|---|---|---|
| `customer` | a `customer_id` | The customer and **everything linked**: orders, order lines, payments, tickets |
| `order` | an `order_id` | The order, its order lines and its payments |

A hold on a whole fiscal year is not supported yet (bonus B7).

## 4. What a hold blocks

| Action of the job | Blocked by an active hold? |
|---|---|
| Delete | **Yes** |
| Archive to `finance_archive` | **Yes** (the data stays where the case team can find it) |
| Anonymise `card_last4` | **Yes** |
| Delete marketing data | **No, never.** Someone who objected must never be mailed again, even if their other data is on hold |

Every skipped row is counted in `governance.lifecycle_log.rows_skipped_hold`, with the `hold_id` in `hold_ids`.

## 5. How a hold is recorded

One row per hold in `governance.legal_hold`, with **no personal data**:

| Column | Content |
|---|---|
| `hold_id` | `H-001`, `H-002`… |
| `case_reference` | Case number, e.g. `TAX-AUDIT-2027-03` (no name) |
| `scope_type`, `scope_value` | See §3 |
| `reason` | One of the reasons in §1 |
| `requested_by` | Role of the requester |
| `approved_by_dpo` | DPO who approved |
| `start_date` | Start of the hold |
| `review_date` | `start_date` + 6 months, then every 6 months |
| `end_date` | Empty while the hold is active |

A hold is **active** on a date `as_of` when `start_date <= as_of` and (`end_date` is empty or `end_date > as_of`).

## 6. Life of a hold

1. The requester sends the case to the DPO.
2. The DPO approves or refuses.
3. If approved, the Custodian inserts the row in `governance.legal_hold`.
4. Each lifecycle run skips the data in scope and logs the `hold_id`.
5. **Every 6 months**, the DPO and the requester decide to keep or lift the hold; `review_date` is moved forward.
6. When the case ends, the DPO sets `end_date`. Data whose retention has already expired is purged **at the next run**.

While a hold is active, the data in scope is restricted to the people working on the case. If the customer asks for erasure during a hold, the data is kept (GDPR art. 17(3)(e), legal claims) and the customer is told what is kept and why.

## 7. Who does what (RACI)

See [raci.md](raci.md).
