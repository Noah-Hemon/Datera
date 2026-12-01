#!/usr/bin/env python3
"""Data lifecycle job for ShopFast (Topic 9).

Usage:
    python project/lifecycle/lifecycle.py --mode dry-run --as-of 2029-12-01
    python project/lifecycle/lifecycle.py --mode execute --as-of 2029-12-01 \
        --rules project/lifecycle/sample_rules.yml

The simulated "today" is always given with --as-of: the PC clock is never
changed, which keeps every run reproducible.

Database connection settings come from the standard PostgreSQL environment
variables (PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD), with defaults that
match the local shopfast-kit container.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

import psycopg2

from rules import RulesError, load_rules

# project/lifecycle/lifecycle.py -> parents[1] is the project/ directory.
PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RULES_PATH = PROJECT_DIR / "config" / "retention_rules.yml"


def parse_iso_date(value: str) -> dt.date:
    """argparse type: accept only YYYY-MM-DD dates."""
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid date {value!r}, expected YYYY-MM-DD")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Apply the ShopFast data retention rules (dry-run or execute)."
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=("dry-run", "execute"),
        help="dry-run computes and logs without changing data; execute applies the rules",
    )
    parser.add_argument(
        "--as-of",
        required=True,
        dest="as_of",
        type=parse_iso_date,
        metavar="YYYY-MM-DD",
        help="simulated current date used to evaluate retention periods",
    )
    parser.add_argument(
        "--rules",
        type=Path,
        default=DEFAULT_RULES_PATH,
        help=f"retention rules file (default: {DEFAULT_RULES_PATH})",
    )
    return parser.parse_args(argv)


def connect():
    """Open a PostgreSQL connection (autocommit is off: one explicit transaction)."""
    return psycopg2.connect(
        host=os.environ.get("PGHOST", "localhost"),
        port=int(os.environ.get("PGPORT", "5432")),
        dbname=os.environ.get("PGDATABASE", "shopfast"),
        user=os.environ.get("PGUSER", "shopfast_admin"),
        # If PGPASSWORD is unset this is None and libpq falls back to its own lookup.
        password=os.environ.get("PGPASSWORD"),
    )


def create_run(cur, db_mode: str, as_of: dt.date) -> int:
    """Insert the run row (status 'running') and return its run_id."""
    cur.execute(
        """
        INSERT INTO governance.lifecycle_run (mode, as_of_date)
        VALUES (%s, %s)
        RETURNING run_id
        """,
        (db_mode, as_of),
    )
    return cur.fetchone()[0]


def finish_run(cur, run_id: int, status: str) -> None:
    """Close the run row with its final status."""
    cur.execute(
        """
        UPDATE governance.lifecycle_run
           SET finished_at = now(), status = %s
         WHERE run_id = %s
        """,
        (status, run_id),
    )


def refresh_anonymous_aggregate(cur) -> None:
    """Refresh Kevin's k-anonymous aggregate before any purge."""
    cur.execute("SELECT analytics.refresh_sales_monthly_anon()")


def active_hold_ids(cur, scope_type: str, scope_value: str,
                    as_of: dt.date) -> list[str]:
    cur.execute(
        """
        SELECT hold_id
          FROM governance.legal_hold
         WHERE scope_type = %s
           AND scope_value = %s
           AND approved_by_dpo IS NOT NULL
           AND start_date <= %s
           AND (end_date IS NULL OR end_date > %s)
         ORDER BY hold_id
        """,
        (scope_type, scope_value, as_of, as_of),
    )
    return [row[0] for row in cur.fetchall()]


def payment_hold_ids(cur, payment_id: str, as_of: dt.date) -> list[str]:
    cur.execute(
        """
        SELECT o.order_id, o.customer_id
          FROM raw.payments p
          LEFT JOIN raw.orders o ON o.order_id = p.order_id
         WHERE p.payment_id = %s
        """,
        (payment_id,),
    )
    row = cur.fetchone()
    if row is None:
        return []

    order_id, customer_id = row
    hold_ids: set[str] = set()
    if order_id:
        hold_ids.update(active_hold_ids(cur, "order", str(order_id), as_of))
    if customer_id:
        hold_ids.update(active_hold_ids(cur, "customer", str(customer_id), as_of))
    return sorted(hold_ids)


def log_lifecycle_action(cur, run_id: int, rule_id: str, table_name: str,
                         action: str, candidate: int, affected: int,
                         held: int, hold_ids: list[str], bad_dates: int,
                         legal_reason: str | None) -> None:
    cur.execute(
        """
        INSERT INTO governance.lifecycle_log
          (run_id, rule_id, table_name, action, rows_candidate, rows_affected,
           rows_skipped_hold, hold_ids, rows_skipped_bad_date, legal_reason)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (run_id, rule_id, table_name, action, candidate, affected, held,
         hold_ids, bad_dates, legal_reason),
    )


def add_months(value: dt.date, months: int) -> dt.date:
    month_index = value.year * 12 + value.month - 1 + months
    year, month_zero_based = divmod(month_index, 12)
    month = month_zero_based + 1

    day = value.day
    while True:
        try:
            return dt.date(year, month, day)
        except ValueError:
            day -= 1


def process_card_last4(cur, run_id: int, as_of: dt.date,
                       execute: bool, rule) -> None:
    """Anonymise card_last4 for payments older than 13 months."""
    cur.execute(
        """
        SELECT payment_id, governance.safe_date(payment_date)
          FROM raw.payments
         WHERE card_last4 IS NOT NULL
           AND btrim(card_last4) <> ''
        """
    )

    candidate = affected = held = bad_dates = 0
    all_hold_ids: set[str] = set()

    for payment_id, payment_date in cur.fetchall():
        if payment_date is None:
            bad_dates += 1
            continue

        if add_months(payment_date, 13) >= as_of:
            continue

        candidate += 1
        hold_ids = payment_hold_ids(cur, str(payment_id), as_of)
        if hold_ids:
            held += 1
            all_hold_ids.update(hold_ids)
            continue

        affected += 1
        if execute:
            cur.execute(
                "UPDATE raw.payments SET card_last4 = NULL WHERE payment_id = %s",
                (payment_id,),
            )

    log_lifecycle_action(
        cur, run_id, rule.rule_id, rule.table, "ANONYMISE",
        candidate, affected, held, sorted(all_hold_ids), bad_dates,
        rule.extra.get("legal_basis"),
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # The CLI uses "dry-run"; the database constraint uses "dry_run".
    db_mode = args.mode.replace("-", "_")

    try:
        rules = load_rules(args.rules)
    except RulesError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        conn = connect()
    except psycopg2.OperationalError as exc:
        print(f"Error: cannot connect to the database: {exc}", file=sys.stderr)
        return 1

    try:
        # One single transaction for the whole run: "with conn" commits on
        # success and rolls back if anything raises.
        with conn:
            with conn.cursor() as cur:
                run_id = create_run(cur, db_mode, args.as_of)
                print(
                    f"Run {run_id}: mode={args.mode}, as_of={args.as_of}, "
                    f"{len(rules)} rule(s) loaded from {args.rules}"
                )

                if db_mode == "execute":
                    refresh_anonymous_aggregate(cur)

                card_rule = next((r for r in rules if r.rule_id == "R03_card_last4"), None)
                if card_rule is not None:
                    process_card_last4(cur, run_id, args.as_of,
                                       db_mode == "execute", card_rule)

                finish_run(cur, run_id, "success")
    except psycopg2.Error as exc:
        print(f"Error: database failure, transaction rolled back: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())