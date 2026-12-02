"""Evidence report for one run of the lifecycle job (for the auditor).

Usage:
    python project/privacy/evidence_report.py                 # latest run
    python project/privacy/evidence_report.py --run-id 3
    python project/privacy/evidence_report.py --run-id 3 --out report.md

Reads governance.lifecycle_run, governance.lifecycle_log and governance.legal_hold,
then checks in the database that nothing is left past its retention period.
The report holds no personal data: counts, rule names and hold numbers only.
The database is opened read-only: the report never changes data.
"""

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

import psycopg2

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "project" / "lifecycle"))
from rules import load_rules  # noqa: E402  (same rules loader as the job)

RULES_PATH = ROOT / "project" / "config" / "retention_rules.yml"

# Active holds at the as_of date, and everything they protect.
HELD = """
WITH held AS (
    SELECT scope_type, scope_value FROM governance.legal_hold
     WHERE approved_by_dpo IS NOT NULL
       AND start_date <= %(as_of)s
       AND (end_date IS NULL OR end_date > %(as_of)s)
),
held_customers AS (
    SELECT scope_value AS customer_id FROM held WHERE scope_type = 'customer'
),
held_orders AS (
    SELECT scope_value AS order_id FROM held WHERE scope_type = 'order'
    UNION
    SELECT order_id FROM raw.orders
     WHERE customer_id IN (SELECT customer_id FROM held_customers)
)
"""

# One check per rule: rows still in raw although their period is over
# (rows under an active hold excepted). Expected result: 0.
RULE_CHECKS = {
    "R01_customer_inactive": (
        "Customers inactive for longer than the period",
        HELD + """,
        last_activity AS (
            SELECT c.customer_id,
                   greatest(max(governance.safe_date(c.signup_date)),
                            (SELECT max(governance.safe_date(o.order_date))
                               FROM raw.orders o WHERE o.customer_id = c.customer_id),
                            (SELECT max(governance.safe_date(t.created_at))
                               FROM raw.support_tickets t WHERE t.customer_id = c.customer_id)) AS d
              FROM raw.customers c
             GROUP BY c.customer_id
        )
        SELECT count(*) FROM last_activity
         WHERE d + %(period)s::interval < %(as_of)s
           AND customer_id NOT IN (SELECT customer_id FROM held_customers)
        """,
    ),
    "R02_orders_archive": (
        "Orders still in raw after the end of their year + period",
        HELD + """
        SELECT count(*) FROM raw.orders o
         WHERE make_date(extract(year FROM governance.safe_date(o.order_date))::int, 12, 31)
               + %(period)s::interval < %(as_of)s
           AND NOT EXISTS (SELECT 1 FROM held_orders h WHERE h.order_id = o.order_id)
        """,
    ),
    "R03_card_last4": (
        "Payments that still show card digits after the period",
        HELD + """
        SELECT count(*) FROM raw.payments p
         WHERE nullif(trim(p.card_last4), '') IS NOT NULL
           AND governance.safe_date(p.payment_date) + %(period)s::interval < %(as_of)s
           AND NOT EXISTS (SELECT 1 FROM held_orders h WHERE h.order_id = p.order_id)
        """,
    ),
    "R06_support_ticket": (
        "Support tickets older than the period",
        HELD + """
        SELECT count(*) FROM raw.support_tickets t
         WHERE governance.safe_date(t.created_at) + %(period)s::interval < %(as_of)s
           AND t.customer_id NOT IN (SELECT customer_id FROM held_customers)
        """,
    ),
}

# Checks not tied to one rule. Expected result: 0.
OTHER_CHECKS = [
    (
        "Archived orders that are still in raw (archive must move, not copy)",
        """SELECT count(*) FROM finance_archive.orders f
            WHERE EXISTS (SELECT 1 FROM raw.orders o WHERE o.order_id = f.order_id)""",
    ),
    (
        "Card digits or contact columns in finance_archive",
        """SELECT count(*) FROM information_schema.columns
            WHERE table_schema = 'finance_archive'
              AND column_name IN ('card_last4', 'email', 'phone', 'birth_date')""",
    ),
]

# Information only: rows the job refuses to touch.
INFO_CHECKS = [
    (
        "Orders with an unreadable date (left for review)",
        "SELECT count(*) FROM raw.orders WHERE governance.safe_date(order_date) IS NULL",
    ),
    (
        "Customers with an unreadable signup date (left for review)",
        """SELECT count(*) FROM (SELECT customer_id FROM raw.customers GROUP BY customer_id
            HAVING max(governance.safe_date(signup_date)) IS NULL) x""",
    ),
]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Evidence report for one lifecycle run.")
    parser.add_argument("--run-id", type=int, help="run to report on (default: the latest run)")
    parser.add_argument("--out", type=Path, help="output file (default: project/evidence/run_<id>_<mode>_<as_of>.md)")
    return parser.parse_args(argv)


def connect():
    """Same connection settings as the lifecycle job."""
    return psycopg2.connect(
        host=os.environ.get("PGHOST", "localhost"),
        port=int(os.environ.get("PGPORT", "5432")),
        dbname=os.environ.get("PGDATABASE", "shopfast"),
        user=os.environ.get("PGUSER", "shopfast_admin"),
        password=os.environ.get("PGPASSWORD"),
    )


def md_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for row in rows:
        lines.append("| " + " | ".join("" if v is None else str(v) for v in row) + " |")
    return lines


def build_report(cur, run_id):
    cur.execute(
        """SELECT run_id, mode, as_of_date, policy_version, started_at, finished_at, status, executed_by
             FROM governance.lifecycle_run WHERE run_id = %s""",
        (run_id,),
    )
    run = cur.fetchone()
    if run is None:
        return None
    _, mode, as_of, policy_version, started_at, finished_at, status, executed_by = run

    lines = [
        f"# Evidence report - lifecycle run {run_id}",
        "",
        f"- Mode: **{mode}** (simulated date as_of = {as_of})",
        f"- Status: **{status}**",
        f"- Policy version: {policy_version or 'not recorded'}",
        f"- Started: {started_at} · Finished: {finished_at}",
        f"- Run by database account: {executed_by}",
        f"- Report generated: {dt.datetime.now():%Y-%m-%d %H:%M}",
        "",
        "This report holds no personal data: only counts, rule names and hold numbers.",
        "Who is under a hold is only in governance.legal_hold (restricted).",
        "",
        "## What each rule did",
        "",
    ]
    if mode == "dry_run":
        lines += ["Dry-run: these are the rows that **would** be affected. No data was changed.", ""]

    cur.execute(
        """SELECT rule_id, table_name, action, rows_candidate, rows_affected,
                  rows_skipped_hold, hold_ids, rows_skipped_bad_date, legal_reason
             FROM governance.lifecycle_log WHERE run_id = %s ORDER BY log_id""",
        (run_id,),
    )
    log_rows = [
        (r[0], r[1], r[2], r[3], r[4], r[5], ", ".join(r[6]) if r[6] else "-", r[7], r[8])
        for r in cur.fetchall()
    ]
    lines += md_table(
        ["Rule", "Table", "Action", "Candidates", "Affected", "Skipped (hold)",
         "Hold ids", "Skipped (bad date)", "Legal reason"],
        log_rows,
    )

    lines += ["", f"## Legal holds active on {as_of}", ""]
    cur.execute(
        """SELECT hold_id, case_reference, scope_type, start_date, review_date, end_date
             FROM governance.legal_hold
            WHERE approved_by_dpo IS NOT NULL
              AND start_date <= %s AND (end_date IS NULL OR end_date > %s)
            ORDER BY hold_id""",
        (as_of, as_of),
    )
    holds = cur.fetchall()
    if holds:
        lines += md_table(["Hold", "Case", "Scope", "Start", "Review", "End"], holds)
    else:
        lines.append("No active hold.")

    lines += ["", "## Checks after the run", ""]
    if mode != "execute" or status != "success":
        lines.append("Not run: checks only make sense after a successful execute run.")
    else:
        periods = {r.rule_id: f"{r.period_value} {r.period_unit}" for r in load_rules(RULES_PATH)}
        checks = []
        for rule_id, (label, sql) in RULE_CHECKS.items():
            if rule_id not in periods:
                continue
            cur.execute(sql, {"as_of": as_of, "period": periods[rule_id]})
            left = cur.fetchone()[0]
            checks.append((f"{label} ({rule_id}, {periods[rule_id]})", left, "PASS" if left == 0 else "FAIL"))
        for label, sql in OTHER_CHECKS:
            cur.execute(sql)
            left = cur.fetchone()[0]
            checks.append((label, left, "PASS" if left == 0 else "FAIL"))
        lines += md_table(["Check (expected 0)", "Rows found", "Result"], checks)

        lines += ["", "Information (rows the job refuses to touch):", ""]
        info = []
        for label, sql in INFO_CHECKS:
            cur.execute(sql)
            info.append((label, cur.fetchone()[0]))
        lines += md_table(["Information", "Rows"], info)

    return mode, as_of, "\n".join(lines) + "\n"


def main(argv=None):
    args = parse_args(argv)
    conn = connect()
    conn.set_session(readonly=True)
    try:
        with conn, conn.cursor() as cur:
            run_id = args.run_id
            if run_id is None:
                cur.execute("SELECT max(run_id) FROM governance.lifecycle_run")
                run_id = cur.fetchone()[0]
            if run_id is None:
                print("No run found in governance.lifecycle_run", file=sys.stderr)
                return 1
            result = build_report(cur, run_id)
            if result is None:
                print(f"Run {run_id} not found", file=sys.stderr)
                return 1
            mode, as_of, text = result
    finally:
        conn.close()

    out = args.out or ROOT / "project" / "evidence" / f"run_{run_id}_{mode}_{as_of}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"Evidence report written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
