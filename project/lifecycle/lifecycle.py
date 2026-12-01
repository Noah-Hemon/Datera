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

                # Rule processing is not implemented yet.
                finish_run(cur, run_id, "success")
    except psycopg2.Error as exc:
        print(f"Error: database failure, transaction rolled back: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())