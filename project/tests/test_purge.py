"""Purge tests.

Written from the "Expected outcome" table of project/policy/retention_schedule.md,
not from the job's code. Test data: SEED in conftest.py.
"""


def ids(db, sql):
    cur = db.cursor()
    cur.execute(sql)
    return {row[0] for row in cur.fetchall()}


def test_today_deletes_the_backlog(db, job):
    # customer 8: signed up 2022, no order, no ticket -> already over 3 years
    job("execute", "2026-12-01")
    customers = ids(db, "SELECT customer_id FROM raw.customers")
    assert "8" not in customers
    assert {"1", "2", "3"} <= customers


def test_inactive_customer_kept_at_2_years_deleted_at_3_years(db, job):
    job("execute", "2028-12-01")
    assert {"1", "2"} <= ids(db, "SELECT customer_id FROM raw.customers")

    job("execute", "2029-12-01")
    assert not {"1", "2"} & ids(db, "SELECT customer_id FROM raw.customers")


def test_deleted_customer_keeps_its_invoices(db, job):
    # customer 2 is deleted at +3 years; its 2026 order is archived early
    job("execute", "2029-12-01")
    identities = ids(db, "SELECT customer_id FROM finance_archive.invoice_customers")
    assert "2" in identities
    assert {"7", "13"} <= identities   # only 2025 orders, archived earlier in the run
    # customers 1 and 8 never ordered: no invoice, so their name and address are not kept
    assert not {"1", "8"} & identities
    assert "10" in ids(db, "SELECT order_id FROM finance_archive.orders")
    assert "10" not in ids(db, "SELECT order_id FROM raw.orders")
    assert "100" in ids(db, "SELECT payment_id FROM finance_archive.payments")

    # the archive never keeps card digits nor contact data
    archive_columns = ids(
        db,
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'finance_archive'",
    )
    assert not {"card_last4", "email", "phone", "birth_date"} & archive_columns

    # the evidence log counts the archived identities
    cur = db.cursor()
    cur.execute(
        "SELECT rows_affected FROM governance.lifecycle_log "
        "WHERE table_name = 'finance_archive.invoice_customers'"
    )
    assert cur.fetchone()[0] >= 1


def test_2025_order_archived_by_the_order_rule(db, job):
    # order 13 (2025) of customer 13, who is still active:
    # 31 Dec 2025 + 3 years < 2029-01-15, so the order goes to the archive
    # even though its customer stays
    job("execute", "2029-01-15")
    assert "13" in ids(db, "SELECT order_id FROM finance_archive.orders")
    assert "13" not in ids(db, "SELECT order_id FROM raw.orders")
    assert "13" in ids(db, "SELECT customer_id FROM raw.customers")


def test_card_last4_emptied_after_13_months(db, job):
    cur = db.cursor()
    job("execute", "2026-12-01")
    cur.execute("SELECT payment_id, card_last4 FROM raw.payments WHERE payment_id IN ('100', '101')")
    cards = dict(cur.fetchall())
    assert cards["101"] is None      # paid 2025-06-15: backlog
    assert cards["100"] == "4242"    # paid 2026-02-10: not yet 13 months

    job("execute", "2028-12-01")
    cur.execute("SELECT card_last4 FROM raw.payments WHERE payment_id = '100'")
    assert cur.fetchone()[0] is None


def test_tickets_and_marketing_deleted_at_3_years(db, job):
    job("execute", "2028-12-01")
    assert "200" in ids(db, "SELECT ticket_id FROM raw.support_tickets")

    job("execute", "2029-12-01")
    assert "200" not in ids(db, "SELECT ticket_id FROM raw.support_tickets")
    assert "2" not in ids(db, "SELECT customer_id FROM raw.marketing_campaign_export")


def test_unreadable_date_is_never_deleted(db, job):
    # customer 5 has signup_date 'n/a'
    job("execute", "2029-12-01")
    assert "5" in ids(db, "SELECT customer_id FROM raw.customers")

    cur = db.cursor()
    cur.execute(
        "SELECT max(rows_skipped_bad_date) FROM governance.lifecycle_log "
        "WHERE rule_id = 'R01_customer_inactive'"
    )
    assert cur.fetchone()[0] >= 1


def test_ambiguous_date_read_with_the_separator(db, job):
    # customer 9: '12-01-2026', dash = month first -> 1 Dec 2026.
    # On 2029-06-01 it must be kept (2026-12-01 + 3 years is later).
    # Read the wrong way (12 Jan 2026) it would already be deleted.
    job("execute", "2029-06-01")
    assert "9" in ids(db, "SELECT customer_id FROM raw.customers")


def test_analytics_follows_the_purge(db, job):
    job("execute", "2029-12-01")
    assert "2" not in ids(db, "SELECT customer_id::text FROM analytics.customers")
    assert "10" not in ids(db, "SELECT order_id::text FROM analytics.orders")