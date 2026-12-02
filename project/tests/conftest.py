import os
import subprocess
import sys
from pathlib import Path

import psycopg2
import pytest


ROOT = Path(__file__).resolve().parents[2]
TEST_DB = "shopfast_test"
PARAMS = {
    "host": os.getenv("PGHOST", "localhost"),
    "port": os.getenv("PGPORT", "5432"),
    "user": os.getenv("PGUSER", "shopfast_admin"),
    "password": os.getenv("PGPASSWORD", ""),
}


def connect(dbname):
    return psycopg2.connect(dbname=dbname, **PARAMS)


def run_file(cur, path):
    cur.execute(Path(path).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def test_db():
    admin = connect("postgres")
    admin.autocommit = True
    cur = admin.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
    cur.execute(f"CREATE DATABASE {TEST_DB}")
    admin.close()

    conn = connect(TEST_DB)
    conn.autocommit = True
    cur = conn.cursor()
    here = Path(__file__).parent
    run_file(cur, here / "provisional_schema.sql")
    gov = ROOT / "project/db/01_governance_schema.sql"
    if gov.exists():
        run_file(cur, gov)
        safe_date = ROOT / "project/db/02_date_parsing.sql"
        if safe_date.exists():
            run_file(cur, safe_date)
    else:
        run_file(cur, here / "provisional_governance.sql")

    anonymise = ROOT / "project/privacy/anonymise_analytics.sql"
    if anonymise.exists():
        run_file(cur, anonymise)
    conn.close()
    return TEST_DB


SEED = """
-- Fixed test date: 2026-12-01
INSERT INTO raw.customers
  (customer_id, first_name, last_name, email, postal_code, country, signup_date, loyalty_tier)
VALUES
 ('1','Inactif','SansCommande','c1@test.fr','75001','France','2026-01-15','gold'),
 ('2','Inactif','AvecCommande','c2@test.fr','75002','France','2026-01-20','silver'),
 ('3','Actif','Recent','c3@test.fr','75003','France','2026-11-20','gold'),
 ('4','Sous','Hold','c4@test.fr','75004','France','2026-01-20','gold'),
 ('5','Date','Illisible','c5@test.fr','75005','France','n/a','gold'),
 ('6','Date','Ambigue','c6@test.fr','75006','France','03-04-2026','gold'),
 ('7','Client','Commande2025','c7@test.fr','75007','France','2025-02-01','gold'),
 ('8','Deja','Expire','c8@test.fr','75008','France','2022-03-01','gold'),
 -- 9: ambiguous date where the two readings give different results
 --    (dash = month first -> 1 Dec 2026; the wrong reading would be 12 Jan 2026)
 ('9','Date','Ambigue2','c9@test.fr','75009','France','12-01-2026','gold'),
 -- 13: still active (ticket end of Nov 2026) but has a 2025 order
 ('13','Actif','Commande2025','c13@test.fr','75013','France','2024-05-10','silver');
INSERT INTO raw.orders (order_id, customer_id, order_date, total_amount_eur) VALUES
 ('10','2','2026-02-10','25.00'), ('11','7','2025-06-15','40.00'),
 ('13','13','2025-03-01','30.00'),   -- 2025 order of an active customer
 ('14','4','2026-02-01','15.00');    -- order of the customer under hold
INSERT INTO raw.payments (payment_id, order_id, payment_date, card_last4, amount) VALUES
 ('100','10','2026-02-10','4242','25.00'), ('101','11','2025-06-15','1111','40.00'),
 ('103','13','2025-03-01',NULL,'30.00'),
 ('104','14','2026-02-01','9999','15.00');
INSERT INTO raw.support_tickets (ticket_id, customer_id, created_at, subject) VALUES
 ('200','1','2026-03-01','test'),
 ('201','13','2026-11-25T10:00','test'),
 ('202','4','2026-02-02T09:30','test');  -- ticket of the customer under hold
INSERT INTO raw.marketing_campaign_export (customer_id, email, first_name, loyalty_tier, campaign) VALUES
 ('2','c2@test.fr','Inactif','silver','spring_2026'),
 ('13','c13@test.fr','Actif','silver','spring_2026');
INSERT INTO governance.legal_hold
  (hold_id, case_reference, scope_type, scope_value, reason, requested_by,
   approved_by_dpo, start_date, review_date, end_date)
VALUES
  ('H-001','CASE-1','customer','4','litige','legal','dpo','2026-11-01','2027-05-01',NULL);
INSERT INTO analytics.customers SELECT * FROM raw.customers;
INSERT INTO analytics.orders SELECT * FROM raw.orders;
"""


@pytest.fixture
def db(test_db):
    conn = connect(test_db)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("SELECT current_database()")
    assert cur.fetchone()[0] == TEST_DB
    cur.execute(
        """DO $$ DECLARE r record; BEGIN
        FOR r IN SELECT schemaname, tablename FROM pg_tables
                 WHERE schemaname IN ('raw','analytics','governance','finance_archive')
        LOOP EXECUTE format('TRUNCATE %I.%I CASCADE', r.schemaname, r.tablename);
        END LOOP; END $$;"""
    )
    cur.execute(SEED)
    yield conn
    conn.close()


def run_job(mode, as_of):
    """Run the lifecycle job against the isolated test database."""
    env = {**os.environ, "PGDATABASE": TEST_DB}
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "project/lifecycle/lifecycle.py"),
            "--mode",
            mode,
            "--as-of",
            as_of,
        ],
        env=env,
        capture_output=True,
        text=True,
        cwd=ROOT,
    )


@pytest.fixture
def job():
    """Run the job and fail the test with the job's error if it crashes."""
    def _run(mode, as_of):
        result = run_job(mode, as_of)
        assert result.returncode == 0, result.stderr
        return result
    return _run