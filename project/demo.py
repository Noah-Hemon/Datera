#!/usr/bin/env python3
"""Live demo of the ShopFast lifecycle job (T9 - Data Retention & Lifecycle).

    python project/demo.py            # demo on the current database
    python project/demo.py --reset    # reset the database to the raw CSV data first
    python project/demo.py --no-pause # run every step without waiting for Enter

Steps: tests -> backlog today -> legal hold -> dry-run at +3 years
-> execute at +3 years -> evidence log. Connection: PG* environment variables (see README).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import psycopg2

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parent
JOB = PROJECT / "lifecycle" / "lifecycle.py"
TODAY = "2026-12-01"
PLUS_3Y = "2029-12-01"
HOLD_CUSTOMER = "10005"  # set by db/legal_hold_examples.sql
SETUP_FILES = [
    "db/00_setup_analytics.sql",
    "db/01_governance_schema.sql",
    "db/02_date_parsing.sql",
    "privacy/anonymise_analytics.sql",
    "db/03_rbac.sql",
]

# Connection settings, passed on to the job and to pytest (defaults = shopfast-kit container).
for name, default in {"PGHOST": "localhost", "PGPORT": "5432", "PGUSER": "shopfast_admin",
                      "PGPASSWORD": "shopfast_admin", "PGDATABASE": "shopfast"}.items():
    os.environ.setdefault(name, default)
PAUSE = True


def connect():
    conn = psycopg2.connect(
        host=os.environ["PGHOST"],
        port=int(os.environ["PGPORT"]),
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
    )
    conn.autocommit = True
    return conn


def step(number: int, title: str, summary: str) -> None:
    print(f"\n\n━━━  Step {number} · {title}  ━━━")
    print(f"     {summary}\n")
    if PAUSE:
        input("     ▸ Enter")
        print()


def table(cur, sql: str, params=None) -> None:
    """Print a query result as a small text table."""
    cur.execute(sql, params)
    headers = [d[0] for d in cur.description]
    rows = [["" if v is None else str(v) for v in row] for row in cur.fetchall()]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(headers)]
    print("     " + "   ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("     " + "   ".join("─" * w for w in widths))
    for row in rows:
        print("     " + "   ".join(v.ljust(w) for v, w in zip(row, widths)))


def line(label: str, value) -> None:
    print(f"     {label:<34} {value}")


def run_job(mode: str, as_of: str) -> None:
    result = subprocess.run([sys.executable, str(JOB), "--mode", mode, "--as-of", as_of],
                            cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stderr)
        sys.exit("     Job failed: switch to plan B (project/evidence/).")


def show_last_run(cur) -> None:
    table(
        cur,
        """
        SELECT l.rule_id AS "Rule", l.table_name AS "Table", lower(l.action) AS "Action",
               l.rows_affected AS "Rows", l.rows_skipped_hold AS "Kept (hold)",
               l.rows_skipped_bad_date AS "Kept (bad date)"
        FROM governance.lifecycle_log l
        WHERE l.run_id = (SELECT max(run_id) FROM governance.lifecycle_run)
          AND l.action <> 'CHECK'
        ORDER BY l.log_id
        """,
    )


def count(cur, sql: str, params=None):
    cur.execute(sql, params)
    return cur.fetchone()[0]


def run_sql_file(cur, relative_path: str) -> None:
    cur.execute((PROJECT / relative_path).read_text(encoding="utf-8"))


def reset_database() -> None:
    print("Resetting the database...")
    kit = ROOT / "shopfast-kit"
    quiet = {"cwd": kit, "check": True, "capture_output": True}
    subprocess.run(["docker", "compose", "down", "-v"], **quiet)
    subprocess.run(["docker", "compose", "up", "-d"], **quiet)
    for _ in range(60):  # the CSV files are loaded at first start
        try:
            conn = connect()
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM raw.marketing_campaign_export")
            break
        except psycopg2.Error:
            time.sleep(2)
    else:
        sys.exit("The database did not start in 2 minutes.")
    for path in SETUP_FILES:
        run_sql_file(cur, path)
    conn.close()
    print("Database ready: raw ShopFast data, nothing purged yet.")


def main() -> int:
    global PAUSE
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="reset the database and run the setup SQL files first")
    parser.add_argument("--no-pause", action="store_true", help="do not wait for Enter between steps")
    args = parser.parse_args()
    PAUSE = not args.no_pause

    if args.reset:
        reset_database()

    # Step 0 - tests
    step(0, "Tests", "Every rule of the policy is checked on a separate test database.")
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", str(PROJECT / "tests")],
                           cwd=ROOT, capture_output=True, text=True)
    summary = (tests.stdout.strip().splitlines() or ["no output"])[-1].strip("= ")
    line("Result", summary)

    conn = connect()
    cur = conn.cursor()

    # Step 1 - backlog today
    step(1, "Today's backlog", f"Dry-run on {TODAY}: data already kept too long.")
    run_job("dry-run", TODAY)
    show_last_run(cur)

    # Step 2 - legal hold
    step(2, "Legal hold", f"A dispute: the DPO puts customer {HOLD_CUSTOMER} on hold.")
    run_sql_file(cur, "db/legal_hold_examples.sql")
    cur.execute("SELECT hold_id, reason, start_date FROM governance.legal_hold ORDER BY hold_id")
    for hold_id, reason, start in cur.fetchall():
        line(f"Hold {hold_id}", f"{reason}, active since {start}")

    # Step 3 - dry-run at +3 years
    step(3, "Clock +3 years · dry-run", f"Simulation on {PLUS_3Y}: counts only, no data changed.")
    before = count(cur, "SELECT count(*) FROM raw.customers")
    run_job("dry-run", PLUS_3Y)
    show_last_run(cur)
    print()
    line("Customers in the database", f"{before} → {count(cur, 'SELECT count(*) FROM raw.customers')} (unchanged)")

    # Step 4 - execute at +3 years
    step(4, "Clock +3 years · execute", "The rules are applied for real.")
    run_job("execute", PLUS_3Y)
    line("Customers left", f"{before} → {count(cur, 'SELECT count(*) FROM raw.customers')}")
    on_hold = count(cur, "SELECT count(*) FROM raw.customers WHERE customer_id = %s", (HOLD_CUSTOMER,))
    line(f"Customer {HOLD_CUSTOMER} (on hold)", "still there ✔" if on_hold else "deleted ✘")
    line("Billing identities archived", count(cur, "SELECT count(*) FROM finance_archive.invoice_customers"))
    line("Orders archived", count(cur, "SELECT count(*) FROM finance_archive.orders"))
    line("Card numbers left", count(cur, "SELECT count(*) FROM raw.payments WHERE card_last4 IS NOT NULL"))
    line("Revenue kept anonymously (EUR)", count(cur, "SELECT round(sum(revenue)) FROM analytics.sales_monthly_anon"))
    conn.close()

    # Step 5 - evidence report
    step(5, "Evidence report", "Proof for the auditor: counts and rules only, no personal data.")
    known = set((PROJECT / "evidence").glob("run_*.md"))
    result = subprocess.run([sys.executable, str(PROJECT / "privacy" / "evidence_report.py")],
                            cwd=ROOT, capture_output=True, text=True)
    reports = sorted(set((PROJECT / "evidence").glob("run_*.md")) - known, key=lambda f: f.stat().st_mtime)
    if result.returncode != 0 or not reports:
        print(result.stderr)
        return 1
    text = reports[-1].read_text(encoding="utf-8")
    line("Checks passed", f"{text.count('| PASS |')} / {text.count('| PASS |') + text.count('| FAIL |')}")
    line("Report", reports[-1].relative_to(ROOT))
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
