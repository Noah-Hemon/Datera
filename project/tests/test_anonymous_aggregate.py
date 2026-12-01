def test_aggregate_k5_and_small_groups_merged(db):
    cur = db.cursor()
    cur.execute(
        """
        INSERT INTO raw.customers (customer_id, country, signup_date)
          SELECT 'A'||g, 'France', '2026-01-10' FROM generate_series(1,6) g;
        INSERT INTO raw.customers (customer_id, country, signup_date)
          SELECT 'B'||g, 'Germany', '2026-01-10' FROM generate_series(1,2) g;
        INSERT INTO raw.orders (order_id, customer_id, order_date, total_amount_eur)
          SELECT 'O'||customer_id, customer_id, '2026-03-05', '10.00'
          FROM raw.customers WHERE customer_id ~ '^[AB]';
        INSERT INTO analytics.customers
          SELECT * FROM raw.customers WHERE customer_id ~ '^[AB]';
        INSERT INTO analytics.orders
          SELECT * FROM raw.orders WHERE customer_id ~ '^[AB]';
        SELECT analytics.refresh_sales_monthly_anon();
        """
    )
    cur.execute(
        "SELECT month, country, orders_count, revenue, customers_in_group "
        "FROM analytics.sales_monthly_anon ORDER BY 1, 2"
    )
    rows = cur.fetchall()
    assert all(row[4] >= 5 for row in rows)
    assert len(rows) == 1
    assert (
        str(rows[0][0]),
        rows[0][1],
        rows[0][2],
        float(rows[0][3]),
        rows[0][4],
    ) == ("2026-03-01", "FR", 8, 80.0, 8)

    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'analytics' AND table_name = 'sales_monthly_anon'"
    )
    assert "customer_id" not in {column[0] for column in cur.fetchall()}

def test_aggregate_works_with_country_code_column(db):
    """Le vrai analytics.customers expose country_code au lieu de country."""
    cur = db.cursor()
    cur.execute("ALTER TABLE analytics.customers RENAME COLUMN country TO country_code")
    try:
        cur.execute(
            """
            INSERT INTO raw.customers (customer_id, country, signup_date)
              SELECT 'A'||g, 'FR', '2026-01-10' FROM generate_series(1,6) g;
            INSERT INTO raw.orders (order_id, customer_id, order_date, total_amount_eur)
              SELECT 'O'||customer_id, customer_id, '2026-03-05', '10.00'
              FROM raw.customers WHERE customer_id ~ '^A';
            INSERT INTO analytics.customers (customer_id, country_code)
              SELECT customer_id, country FROM raw.customers WHERE customer_id ~ '^A';
            INSERT INTO analytics.orders
              SELECT * FROM raw.orders WHERE customer_id ~ '^A';
            SELECT analytics.refresh_sales_monthly_anon();
            """
        )
        cur.execute("SELECT country, orders_count, customers_in_group FROM analytics.sales_monthly_anon")
        assert cur.fetchall() == [("FR", 6, 6)]
    finally:
        cur.execute("ALTER TABLE analytics.customers RENAME COLUMN country_code TO country")