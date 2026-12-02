-- Example legal hold for the lifecycle job (customer 10005, inactive at +3 years).
-- Place the hold before running the lifecycle job.
-- Lift the hold by running the lifted-hold block below.

BEGIN;

INSERT INTO governance.legal_hold
  (hold_id, case_reference, scope_type, scope_value, reason,
   requested_by, approved_by_dpo, start_date, review_date, end_date)
VALUES
  ('H-001', 'DEMO-CASE-001', 'customer', '10005', 'litige',
   'Owner & Lead', 'DPO', DATE '2026-12-01', DATE '2027-06-01', NULL)
ON CONFLICT (hold_id) DO UPDATE
SET case_reference = EXCLUDED.case_reference,
    scope_type = EXCLUDED.scope_type,
    scope_value = EXCLUDED.scope_value,
    reason = EXCLUDED.reason,
    requested_by = EXCLUDED.requested_by,
    approved_by_dpo = EXCLUDED.approved_by_dpo,
    start_date = EXCLUDED.start_date,
    review_date = EXCLUDED.review_date,
    end_date = NULL;

COMMIT;

-- Lift H-001 (run this block separately to end the hold; the next run deletes what is expired):
-- BEGIN;
-- UPDATE governance.legal_hold
-- SET end_date = DATE '2026-12-02'
-- WHERE hold_id = 'H-001';
-- COMMIT;
