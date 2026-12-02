#!/usr/bin/env python3
"""Data lifecycle job for ShopFast (Topic 9).

Usage:
    python project/lifecycle/lifecycle.py --mode dry-run --as-of 2029-12-01
    python project/lifecycle/lifecycle.py --mode execute --as-of 2029-12-01 \
        --rules project/config/retention_rules.yml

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
        INSERT INTO governance.lifecycle_run (mode, as_of_date, policy_version)
        VALUES (%s, %s, %s)
        RETURNING run_id
        """,
        (db_mode, as_of, "1.0"),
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
    """Refresh the k-anonymous sales aggregate before any purge."""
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


def add_rule_period(value: dt.date, rule) -> dt.date:
    """Apply a validated rule period (days, months, or years)."""
    if rule.period_unit == "days":
        return value + dt.timedelta(days=rule.period_value)
    if rule.period_unit == "months":
        return add_months(value, rule.period_value)
    # years: same day N years later (29 Feb becomes 28 Feb), never earlier
    return add_months(value, rule.period_value * 12)


def process_card_last4(cur, run_id: int, as_of: dt.date,
                       execute: bool, rule) -> None:
    """Anonymise card_last4 for payments older than the rule period (13 months)."""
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

        if add_rule_period(payment_date, rule) >= as_of:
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


def order_hold_ids(cur, order_id: str, customer_id: str | None,
                   as_of: dt.date) -> list[str]:
    hold_ids: set[str] = set(active_hold_ids(cur, "order", order_id, as_of))
    if customer_id:
        hold_ids.update(active_hold_ids(cur, "customer", str(customer_id), as_of))
    return sorted(hold_ids)


def process_orders_archive(cur, run_id: int, as_of: dt.date,
                           execute: bool, rule) -> None:
    """Archive orders after 3 years following the end of their fiscal year.

    Orders are counted by order_id (some ids are duplicated in raw). The R04 and
    R05 log lines count order lines and payments, not orders.
    """
    cur.execute(
        """
        SELECT DISTINCT ON (order_id) order_id, customer_id, governance.safe_date(order_date)
          FROM raw.orders
         ORDER BY order_id
        """
    )

    candidate = affected = held = bad_dates = 0
    affected_items = affected_payments = 0
    candidate_items = candidate_payments = 0
    held_items = held_payments = 0
    bad_items = bad_payments = 0
    all_hold_ids: set[str] = set()

    for order_id, customer_id, order_date in cur.fetchall():
        cur.execute("SELECT count(*) FROM raw.order_items WHERE order_id = %s", (order_id,))
        n_items = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM raw.payments WHERE order_id = %s", (order_id,))
        n_payments = cur.fetchone()[0]

        if order_date is None:
            bad_dates += 1
            bad_items += n_items
            bad_payments += n_payments
            continue

        fiscal_end_plus_3 = dt.date(order_date.year + 3, 12, 31)
        if fiscal_end_plus_3 >= as_of:
            continue

        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM finance_archive.orders WHERE order_id = %s)",
            (order_id,),
        )
        if cur.fetchone()[0]:
            continue

        candidate += 1
        candidate_items += n_items
        candidate_payments += n_payments
        hold_ids = order_hold_ids(cur, str(order_id), customer_id, as_of)
        if hold_ids:
            held += 1
            held_items += n_items
            held_payments += n_payments
            all_hold_ids.update(hold_ids)
            continue

        if execute:
            orders, items, payments = archive_order_package(
                cur, run_id, str(order_id), execute=True,
                delete_operational=True,
            )
            affected += 1 if orders else 0
            affected_items += items
            affected_payments += payments
        else:
            cur.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM finance_archive.orders
                     WHERE order_id = %s
                )
                """,
                (order_id,),
            )
            if not cur.fetchone()[0]:
                affected += 1
                cur.execute("SELECT count(*) FROM raw.order_items WHERE order_id = %s", (order_id,))
                affected_items += cur.fetchone()[0]
                cur.execute("SELECT count(*) FROM raw.payments WHERE order_id = %s", (order_id,))
                affected_payments += cur.fetchone()[0]

    log_lifecycle_action(
        cur, run_id, rule.rule_id, rule.table, "ARCHIVE",
        candidate, affected, held, sorted(all_hold_ids), bad_dates,
        rule.extra.get("legal_basis"),
    )
    log_lifecycle_action(
        cur, run_id, "R04_order_items_archive", "raw.order_items", "ARCHIVE",
        candidate_items, affected_items, held_items, sorted(all_hold_ids), bad_items,
        rule.extra.get("legal_basis"),
    )
    log_lifecycle_action(
        cur, run_id, "R05_payments_archive", "raw.payments", "ARCHIVE",
        candidate_payments, affected_payments, held_payments, sorted(all_hold_ids), bad_payments,
        rule.extra.get("legal_basis"),
    )


def customer_last_activity(cur, customer_id: str) -> dt.date | None:
    cur.execute(
        "SELECT governance.safe_date(signup_date) FROM raw.customers WHERE customer_id = %s",
        (customer_id,),
    )
    dates = [row[0] for row in cur.fetchall() if row[0] is not None]

    cur.execute(
        "SELECT governance.safe_date(order_date) FROM raw.orders WHERE customer_id = %s",
        (customer_id,),
    )
    dates.extend(row[0] for row in cur.fetchall() if row[0] is not None)

    cur.execute(
        "SELECT governance.safe_date(created_at) FROM raw.support_tickets WHERE customer_id = %s",
        (customer_id,),
    )
    dates.extend(row[0] for row in cur.fetchall() if row[0] is not None)
    return max(dates) if dates else None


def customer_hold_ids(cur, customer_id: str, as_of: dt.date) -> list[str]:
    holds = set(active_hold_ids(cur, "customer", customer_id, as_of))

    cur.execute("SELECT order_id FROM raw.orders WHERE customer_id = %s", (customer_id,))
    for (order_id,) in cur.fetchall():
        holds.update(active_hold_ids(cur, "order", str(order_id), as_of))
    return sorted(holds)


def process_customer_predelete_archive(cur, run_id: int, as_of: dt.date,
                                       execute: bool, rule) -> None:
    """Archive invoice identity and linked orders before customer deletion."""
    cur.execute("SELECT DISTINCT customer_id FROM raw.customers")

    candidate = affected_identity = held = bad_dates = 0
    affected_orders = affected_items = affected_payments = 0
    all_hold_ids: set[str] = set()
    deleted_customer_ids: set[str] = set()

    for (customer_id,) in cur.fetchall():
        if customer_id is None:
            continue

        last_activity = customer_last_activity(cur, str(customer_id))
        if last_activity is None:
            bad_dates += 1
            continue

        if add_rule_period(last_activity, rule) >= as_of:
            continue

        candidate += 1
        hold_ids = customer_hold_ids(cur, str(customer_id), as_of)
        if hold_ids:
            held += 1
            all_hold_ids.update(hold_ids)
            continue

        cur.execute("SELECT COUNT(*) FROM raw.orders WHERE customer_id = %s", (customer_id,))
        order_count = cur.fetchone()[0]
        # Orders already moved to the archive (by R02 earlier in this run, or in
        # an earlier run) are invoices too: their buyer's identity must be kept.
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM finance_archive.orders WHERE customer_id = %s)",
            (customer_id,),
        )
        has_archived_orders = cur.fetchone()[0]

        if order_count:
            cur.execute("SELECT DISTINCT order_id FROM raw.orders WHERE customer_id = %s", (customer_id,))
            order_ids = [row[0] for row in cur.fetchall()]

            for order_id in order_ids:
                orders, items, payments = archive_order_package(
                    cur, run_id, str(order_id), execute,
                    delete_operational=False,
                )
                affected_orders += 1 if orders else 0
                affected_items += items
                affected_payments += payments

        if order_count or has_archived_orders:
            if execute:
                cur.execute(
                    """
                    INSERT INTO finance_archive.invoice_customers
                      (run_id, customer_id, first_name, last_name, billing_address,
                       postal_code, city, country, retain_until)
                    SELECT %s, c.customer_id, c.first_name, c.last_name, c.address,
                           c.postal_code, c.city, c.country,
                           coalesce(
                               (SELECT max(f.retain_until) FROM finance_archive.orders f
                                 WHERE f.customer_id = c.customer_id),
                               make_date(
                                   coalesce(extract(year FROM governance.safe_date(c.signup_date))::int,
                                            extract(year FROM current_date)::int) + 10,
                                   12,
                                   31
                               )
                           )
                    FROM (
                        SELECT DISTINCT ON (customer_id) *
                        FROM raw.customers
                        WHERE customer_id = %s
                        ORDER BY customer_id
                    ) c
                    WHERE c.customer_id = %s
                      AND NOT EXISTS (
                          SELECT 1 FROM finance_archive.invoice_customers f
                           WHERE f.customer_id = c.customer_id
                      )
                    """,
                    (run_id, customer_id, customer_id),
                )
                affected_identity += cur.rowcount
            else:
                cur.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM finance_archive.invoice_customers
                        WHERE customer_id = %s
                    )
                    """,
                    (customer_id,),
                )
                if not cur.fetchone()[0]:
                    affected_identity += 1
    log_lifecycle_action(
        cur, run_id, rule.rule_id,
        "finance_archive.invoice_customers", "ARCHIVE",
        candidate, affected_identity, held, sorted(all_hold_ids), bad_dates,
        rule.extra.get("legal_basis"),
    )
    log_lifecycle_action(
        cur, run_id, rule.rule_id,
        "finance_archive.orders", "ARCHIVE",
        candidate, affected_orders, held, sorted(all_hold_ids), bad_dates,
        rule.extra.get("legal_basis"),
    )


def process_customer_raw_delete(cur, run_id: int, as_of: dt.date,
                                execute: bool, rule) -> set[str]:
    """Delete inactive raw customer data; children before the customer.

    Every table touched is written to the log, so the evidence shows the
    tickets, marketing rows, payments, order lines and orders deleted with
    their customer (not only the customer rows).
    """
    cur.execute("SELECT DISTINCT customer_id FROM raw.customers")

    candidate = affected = held = bad_dates = 0
    all_hold_ids: set[str] = set()
    deleted_customer_ids: set[str] = set()
    cascade = {
        "raw.support_tickets": 0,
        "raw.marketing_campaign_export": 0,
        "raw.payments": 0,
        "raw.order_items": 0,
        "raw.orders": 0,
    }

    for (customer_id,) in cur.fetchall():
        if customer_id is None:
            continue

        last_activity = customer_last_activity(cur, str(customer_id))
        if last_activity is None:
            bad_dates += 1
            continue

        if add_rule_period(last_activity, rule) >= as_of:
            continue

        candidate += 1
        hold_ids = customer_hold_ids(cur, str(customer_id), as_of)
        if hold_ids:
            held += 1
            all_hold_ids.update(hold_ids)
            continue

        affected += 1
        deleted_customer_ids.add(str(customer_id))

        cur.execute(
            "SELECT DISTINCT order_id FROM raw.orders WHERE customer_id = %s",
            (customer_id,),
        )
        order_ids = [row[0] for row in cur.fetchall()]

        if not execute:
            # dry-run: count what would be deleted, change nothing
            cur.execute("SELECT count(*) FROM raw.support_tickets WHERE customer_id = %s", (customer_id,))
            cascade["raw.support_tickets"] += cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM raw.marketing_campaign_export WHERE customer_id = %s", (customer_id,))
            cascade["raw.marketing_campaign_export"] += cur.fetchone()[0]
            if order_ids:
                cur.execute("SELECT count(*) FROM raw.payments WHERE order_id = ANY(%s)", (order_ids,))
                cascade["raw.payments"] += cur.fetchone()[0]
                cur.execute("SELECT count(*) FROM raw.order_items WHERE order_id = ANY(%s)", (order_ids,))
                cascade["raw.order_items"] += cur.fetchone()[0]
                cascade["raw.orders"] += len(order_ids)
            continue

        cur.execute(
            "DELETE FROM raw.support_tickets WHERE customer_id = %s",
            (customer_id,),
        )
        cascade["raw.support_tickets"] += cur.rowcount
        cur.execute(
            "DELETE FROM raw.marketing_campaign_export WHERE customer_id = %s",
            (customer_id,),
        )
        cascade["raw.marketing_campaign_export"] += cur.rowcount

        if order_ids:
            for order_id in order_ids:
                archive_order_package(
                    cur, run_id, str(order_id), execute=True,
                    delete_operational=False,
                )

            cur.execute(
                "DELETE FROM raw.payments WHERE order_id = ANY(%s)",
                (order_ids,),
            )
            cascade["raw.payments"] += cur.rowcount
            cur.execute(
                "DELETE FROM raw.order_items WHERE order_id = ANY(%s)",
                (order_ids,),
            )
            cascade["raw.order_items"] += cur.rowcount
            cur.execute(
                "DELETE FROM raw.orders WHERE order_id = ANY(%s)",
                (order_ids,),
            )
            cascade["raw.orders"] += len(order_ids)

        cur.execute(
            "DELETE FROM raw.customers WHERE customer_id = %s",
            (customer_id,),
        )

    log_lifecycle_action(
        cur, run_id, rule.rule_id, "raw.customers", "DELETE",
        candidate, affected, held, sorted(all_hold_ids), bad_dates,
        rule.extra.get("legal_basis"),
    )
    # rows deleted together with their customer (orders were archived first)
    for table_name, count in cascade.items():
        log_lifecycle_action(
            cur, run_id, rule.rule_id, table_name, "DELETE",
            count, count, 0, [], 0,
            rule.extra.get("legal_basis"),
        )
    return deleted_customer_ids


def process_analytics_purge(cur, run_id: int, execute: bool,
                           rule, customer_ids: set[str]) -> None:
    """Delete analytics rows for the exact customer IDs removed from raw."""
    affected_orders = affected_customers = 0
    customer_ids = set(customer_ids)

    if execute and customer_ids:
        cur.execute(
            "DELETE FROM analytics.orders WHERE customer_id::text = ANY(%s)",
            (list(customer_ids),),
        )
        affected_orders = cur.rowcount

        cur.execute(
            "DELETE FROM analytics.customers WHERE customer_id::text = ANY(%s)",
            (list(customer_ids),),
        )
        affected_customers = cur.rowcount
    elif not execute:
        cur.execute(
            "SELECT count(*) FROM analytics.orders WHERE customer_id::text = ANY(%s)",
            (list(customer_ids),),
        )
        affected_orders = cur.fetchone()[0]

        cur.execute(
            "SELECT count(*) FROM analytics.customers WHERE customer_id::text = ANY(%s)",
            (list(customer_ids),),
        )
        affected_customers = cur.fetchone()[0]

    log_lifecycle_action(
        cur, run_id, rule.rule_id, "analytics.orders", "DELETE",
        len(customer_ids), affected_orders, 0, [], 0,
        rule.extra.get("legal_basis"),
    )
    log_lifecycle_action(
        cur, run_id, rule.rule_id, "analytics.customers", "DELETE",
        len(customer_ids), affected_customers, 0, [], 0,
        rule.extra.get("legal_basis"),
    )


def process_support_ticket_delete(cur, run_id: int, as_of: dt.date,
                                  execute: bool, rule) -> None:
    """Delete eligible tickets unless their customer is under an active hold."""
    cur.execute(
        "SELECT ticket_id, customer_id, governance.safe_date(created_at) FROM raw.support_tickets"
    )
    candidate = affected = held = bad_dates = 0
    all_hold_ids: set[str] = set()

    for ticket_id, customer_id, created_at in cur.fetchall():
        if created_at is None:
            bad_dates += 1
            continue
        if add_rule_period(created_at, rule) >= as_of:
            continue

        candidate += 1
        hold_ids = customer_hold_ids(cur, str(customer_id), as_of) if customer_id else []
        if hold_ids:
            held += 1
            all_hold_ids.update(hold_ids)
            continue

        affected += 1
        if execute:
            cur.execute("DELETE FROM raw.support_tickets WHERE ticket_id = %s", (ticket_id,))

    log_lifecycle_action(
        cur, run_id, rule.rule_id, rule.table, "DELETE",
        candidate, affected, held, sorted(all_hold_ids), bad_dates,
        rule.extra.get("legal_basis"),
    )


def process_marketing_delete(cur, run_id: int, as_of: dt.date,
                             execute: bool, rule) -> None:
    """Delete inactive marketing rows; legal holds never block marketing deletion."""
    cur.execute("SELECT DISTINCT customer_id FROM raw.marketing_campaign_export")

    candidate = affected = bad_dates = 0
    for (customer_id,) in cur.fetchall():
        if customer_id is None:
            continue

        last_activity = customer_last_activity(cur, str(customer_id))
        if last_activity is None:
            bad_dates += 1
            continue
        if add_rule_period(last_activity, rule) >= as_of:
            continue

        candidate += 1
        cur.execute(
            "SELECT count(*) FROM raw.marketing_campaign_export WHERE customer_id = %s",
            (customer_id,),
        )
        count = cur.fetchone()[0]
        affected += count
        if execute:
            cur.execute(
                "DELETE FROM raw.marketing_campaign_export WHERE customer_id = %s",
                (customer_id,),
            )

    log_lifecycle_action(
        cur, run_id, rule.rule_id, rule.table, "DELETE",
        candidate, affected, 0, [], bad_dates,
        rule.extra.get("legal_basis"),
    )


def final_control(cur, run_id: int, as_of: dt.date) -> bool:
    """Return False when a forced test failure or remaining eligible row is found."""
    if os.environ.get("SHOPFAST_FORCE_FINAL_CHECK_FAIL") == "1":
        log_lifecycle_action(
            cur, run_id, "CHECK", "multiple", "CHECK", 0, 0, 0, [], 0,
            "Forced final-control failure",
        )
        return False

    cur.execute(
        """
        SELECT count(*)
        FROM raw.orders o
        WHERE governance.safe_date(o.order_date) IS NOT NULL
          AND make_date(extract(year FROM governance.safe_date(o.order_date))::int + 3, 12, 31) < %s
          AND NOT EXISTS (
              SELECT 1 FROM governance.legal_hold h
              WHERE h.approved_by_dpo IS NOT NULL
                AND h.start_date <= %s
                AND (h.end_date IS NULL OR h.end_date > %s)
                AND (
                    (h.scope_type = 'order' AND h.scope_value = o.order_id)
                    OR (h.scope_type = 'customer' AND h.scope_value = o.customer_id)
                )
          )
          AND NOT EXISTS (
              SELECT 1 FROM finance_archive.orders f WHERE f.order_id = o.order_id
          )
        """,
        (as_of, as_of, as_of),
    )
    remaining = cur.fetchone()[0]
    log_lifecycle_action(
        cur, run_id, "CHECK", "operational_tables",
        "CHECK", remaining, 0, 0, [], 0,
        None,
    )
    return remaining == 0


def record_failed_run(db_mode: str, as_of: dt.date, reason: str) -> None:
    """Record a failed run after the data transaction has rolled back."""
    conn = connect()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO governance.lifecycle_run
                      (mode, as_of_date, policy_version, status, finished_at)
                    VALUES (%s, %s, %s, 'failed', now())
                    RETURNING run_id
                    """,
                    (db_mode, as_of, "1.0"),
                )
                run_id = cur.fetchone()[0]
                cur.execute(
                    """
                    INSERT INTO governance.lifecycle_log
                      (run_id, rule_id, table_name, action,
                       rows_candidate, rows_affected, rows_skipped_hold,
                       hold_ids, rows_skipped_bad_date, legal_reason)
                    VALUES (%s, 'CHECK', 'operational_tables', 'CHECK',
                            0, 0, 0, '{}', 0, %s)
                    """,
                    (run_id, reason),
                )
    finally:
        conn.close()


def archive_order_package(cur, run_id: int, order_id: str,
                         execute: bool, delete_operational: bool = False) -> tuple[int, int, int]:
    """Archive an order and linked order lines/payments, with no card_last4."""
    affected_orders = affected_items = affected_payments = 0

    cur.execute(
        "SELECT EXISTS (SELECT 1 FROM finance_archive.orders WHERE order_id = %s)",
        (order_id,),
    )
    already_archived = cur.fetchone()[0]

    if execute and not already_archived:
        cur.execute(
            """
            INSERT INTO finance_archive.orders
              (run_id, order_id, customer_id, order_date, status, channel,
               shipping_country, total_amount_eur, retain_until)
            SELECT %s, o.order_id, o.customer_id, o.order_date, o.status, o.channel,
                   o.shipping_country, o.total_amount_eur,
                   make_date(extract(year FROM governance.safe_date(o.order_date))::int + 10, 12, 31)
            FROM raw.orders o
            WHERE o.order_id = %s
              AND governance.safe_date(o.order_date) IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM finance_archive.orders f WHERE f.order_id = o.order_id
              )
            """,
            (run_id, order_id),
        )
        affected_orders += cur.rowcount

    if execute:
        cur.execute(
            """
            INSERT INTO finance_archive.order_items
              (run_id, order_item_id, order_id, product_id, quantity,
               unit_price_eur, retain_until)
            SELECT %s, i.order_item_id, i.order_id, i.product_id, i.quantity,
                   i.unit_price_eur, f.retain_until
            FROM raw.order_items i
            JOIN finance_archive.orders f ON f.order_id = i.order_id
            WHERE i.order_id = %s
              AND NOT EXISTS (
                  SELECT 1 FROM finance_archive.order_items x
                   WHERE x.order_item_id = i.order_item_id
              )
            """,
            (run_id, order_id),
        )
        affected_items = cur.rowcount

        cur.execute(
            """
            INSERT INTO finance_archive.payments
              (run_id, payment_id, order_id, payment_date, method,
               amount, currency, status, retain_until)
            SELECT %s, p.payment_id, p.order_id, p.payment_date, p.method,
                   p.amount, p.currency, p.status, f.retain_until
            FROM raw.payments p
            JOIN finance_archive.orders f ON f.order_id = p.order_id
            WHERE p.order_id = %s
              AND NOT EXISTS (
                  SELECT 1 FROM finance_archive.payments x
                   WHERE x.payment_id = p.payment_id
              )
            """,
            (run_id, order_id),
        )
        affected_payments = cur.rowcount

    if execute and delete_operational:
        cur.execute("DELETE FROM raw.payments WHERE order_id = %s", (order_id,))
        cur.execute("DELETE FROM raw.order_items WHERE order_id = %s", (order_id,))
        cur.execute("DELETE FROM raw.orders WHERE order_id = %s", (order_id,))
        cur.execute("DELETE FROM analytics.orders WHERE order_id::text = %s", (order_id,))

    if not execute:
        cur.execute("SELECT count(*) FROM raw.order_items WHERE order_id = %s", (order_id,))
        affected_items = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM raw.payments WHERE order_id = %s", (order_id,))
        affected_payments = cur.fetchone()[0]
        if not already_archived:
            affected_orders = 1

    return affected_orders, affected_items, affected_payments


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
                    f"Start: mode={args.mode}, as_of={args.as_of}, "
                    f"{len(rules)} rule(s) loaded from {args.rules}"
                )

                if db_mode == "execute":
                    refresh_anonymous_aggregate(cur)

                card_rule = next((r for r in rules if r.rule_id == "R03_card_last4"), None)
                if card_rule is not None:
                    process_card_last4(cur, run_id, args.as_of,
                                       db_mode == "execute", card_rule)

                order_rule = next((r for r in rules if r.rule_id == "R02_orders_archive"), None)
                if order_rule is not None:
                    process_orders_archive(cur, run_id, args.as_of,
                                           db_mode == "execute", order_rule)

                customer_rule = next((r for r in rules if r.rule_id == "R01_customer_inactive"), None)
                deleted_customer_ids: set[str] = set()
                if customer_rule is not None:
                    process_customer_predelete_archive(cur, run_id, args.as_of,
                                                       db_mode == "execute", customer_rule)
                    deleted_customer_ids = process_customer_raw_delete(
                        cur, run_id, args.as_of,
                        db_mode == "execute", customer_rule,
                    )
                    process_analytics_purge(
                        cur, run_id, db_mode == "execute",
                        customer_rule, deleted_customer_ids,
                    )

                support_rule = next((r for r in rules if r.rule_id == "R06_support_ticket"), None)
                if support_rule is not None:
                    process_support_ticket_delete(
                        cur, run_id, args.as_of,
                        db_mode == "execute", support_rule,
                    )

                marketing_rule = next((r for r in rules if r.rule_id == "R07_marketing_list"), None)
                if marketing_rule is not None:
                    process_marketing_delete(
                        cur, run_id, args.as_of,
                        db_mode == "execute", marketing_rule,
                    )

                if db_mode == "execute":
                    if not final_control(cur, run_id, args.as_of):
                        raise RuntimeError("final control check failed")
                    finish_run(cur, run_id, "success")
                    print(f"Run {run_id}: execute finished, data changed")
                else:
                    cur.execute(
                        """
                        SELECT rule_id, table_name, action, rows_candidate,
                               rows_affected, rows_skipped_hold, hold_ids,
                               rows_skipped_bad_date, legal_reason
                          FROM governance.lifecycle_log
                         WHERE run_id = %s
                         ORDER BY log_id
                        """,
                        (run_id,),
                    )
                    preserved_logs = cur.fetchall()

                    conn.rollback()

                    cur.execute(
                        """
                        INSERT INTO governance.lifecycle_run
                          (mode, as_of_date, policy_version, status)
                        VALUES ('dry_run', %s, '1.0', 'running')
                        RETURNING run_id
                        """,
                        (args.as_of,),
                    )
                    dry_run_id = cur.fetchone()[0]
                    for log in preserved_logs:
                        cur.execute(
                            """
                            INSERT INTO governance.lifecycle_log
                              (run_id, rule_id, table_name, action,
                               rows_candidate, rows_affected, rows_skipped_hold,
                               hold_ids, rows_skipped_bad_date, legal_reason)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                            """,
                            (dry_run_id, *log),
                        )
                    cur.execute(
                        """
                        UPDATE governance.lifecycle_run
                           SET finished_at = now(), status = 'success'
                         WHERE run_id = %s
                        """,
                        (dry_run_id,),
                    )
                    print(f"Run {dry_run_id}: dry-run finished, no data changed")
    except RuntimeError as exc:
        conn.rollback()
        try:
            record_failed_run(db_mode, args.as_of, str(exc))
        except psycopg2.Error:
            pass
        print(f"Error: {exc}; transaction rolled back", file=sys.stderr)
        return 1
    except psycopg2.Error as exc:
        conn.rollback()
        try:
            record_failed_run(db_mode, args.as_of, str(exc))
        except psycopg2.Error:
            pass
        print(f"Error: database failure, transaction rolled back: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())