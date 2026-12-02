"""Dry-run tests: the job computes and logs, but no data changes."""


def snapshot(db):
    """One fingerprint (row count + content hash) per table of the data schemas."""
    cur = db.cursor()
    cur.execute(
        "SELECT schemaname, tablename FROM pg_tables "
        "WHERE schemaname IN ('raw', 'analytics', 'finance_archive') ORDER BY 1, 2"
    )
    result = {}
    for schema, table in cur.fetchall():
        cur.execute(
            f'SELECT count(*), md5(coalesce(string_agg(t::text, \'|\' ORDER BY t::text), \'\')) '
            f'FROM "{schema}"."{table}" t'
        )
        result[f"{schema}.{table}"] = cur.fetchone()
    return result


def test_dry_run_changes_no_data(db, job):
    before = snapshot(db)
    job("dry-run", "2029-12-01")
    assert snapshot(db) == before


def test_dry_run_is_logged(db, job):
    job("dry-run", "2029-12-01")
    cur = db.cursor()
    cur.execute(
        "SELECT run_id, mode, status FROM governance.lifecycle_run "
        "ORDER BY run_id DESC LIMIT 1"
    )
    run_id, mode, status = cur.fetchone()
    assert mode == "dry_run"
    assert status == "success"

    # the log says what WOULD happen: customers would be deleted at +3 years
    cur.execute(
        "SELECT rows_affected FROM governance.lifecycle_log "
        "WHERE run_id = %s AND rule_id = 'R01_customer_inactive' "
        "AND table_name = 'raw.customers'",
        (run_id,),
    )
    row = cur.fetchone()
    assert row is not None and row[0] > 0