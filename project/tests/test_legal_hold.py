"""Legal hold tests.

Customer 4 is under hold H-001 (active since 2026-11-01, no end date).
It has an order (14), a payment (104) and a ticket (202).
"""


def ids(db, sql):
    cur = db.cursor()
    cur.execute(sql)
    return {row[0] for row in cur.fetchall()}


def test_hold_keeps_the_customer_and_its_linked_rows(db, job):
    # without the hold, customer 4 would be deleted at +3 years
    job("execute", "2029-12-01")
    assert "4" in ids(db, "SELECT customer_id FROM raw.customers")
    assert "14" in ids(db, "SELECT order_id FROM raw.orders")
    assert "14" not in ids(db, "SELECT order_id FROM finance_archive.orders")
    assert "104" in ids(db, "SELECT payment_id FROM raw.payments")
    assert "202" in ids(db, "SELECT ticket_id FROM raw.support_tickets")


def test_skip_is_logged_with_the_hold_id(db, job):
    job("execute", "2029-12-01")
    cur = db.cursor()
    cur.execute(
        "SELECT sum(rows_skipped_hold) FROM governance.lifecycle_log "
        "WHERE 'H-001' = ANY(hold_ids) "
        "AND run_id = (SELECT max(run_id) FROM governance.lifecycle_run)"
    )
    assert cur.fetchone()[0] >= 1


def test_customer_deleted_once_the_hold_has_ended(db, job):
    job("execute", "2029-12-01")
    assert "4" in ids(db, "SELECT customer_id FROM raw.customers")

    # the DPO ends the hold; the next run deletes what is already expired
    db.cursor().execute(
        "UPDATE governance.legal_hold SET end_date = '2029-01-01' WHERE hold_id = 'H-001'"
    )
    job("execute", "2029-12-01")
    assert "4" not in ids(db, "SELECT customer_id FROM raw.customers")
    assert "4" in ids(db, "SELECT customer_id FROM finance_archive.invoice_customers")