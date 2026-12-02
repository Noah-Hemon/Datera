"""Tests des 3 règles qualité du cycle de vie (voir privacy/quality_rules.md).

QR1 (critique, owner DPO)  : aucune ligne expirée hors hold après un execute.
QR2 (critique, owner Kevin): aucune PII dans governance.lifecycle_log.
QR3 (warning,  owner Noah) : % de dates illisibles par table sous un seuil.

Hypothèses à vérifier / adapter selon ton conftest.py (Q2) :
  * une fixture `conn` donne une connexion psycopg2 sur la base `shopfast_test`,
    déjà remplie avec les lignes fabriquées (y compris un client sous hold,
    une date illisible et un enregistrement expiré à +3 ans) ;
  * `run_lifecycle(conn, mode, as_of, rules_path) -> run_id` est importable
    depuis project/lifecycle/lifecycle.py (contrat, section (d)) ;
  * le YAML est dans project/config/retention_rules.yml ;
  * raw.support_tickets a une colonne customer_id.
"""
import os
import re
import sys
import warnings
from datetime import date
from pathlib import Path

import pytest
import yaml

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "lifecycle"))
import lifecycle as job  # noqa: E402


def run_lifecycle(conn, mode, as_of, rules_path):
    """Adaptateur : le job de Nassim n'expose que main(), pas run_lifecycle()."""
    if hasattr(job, "run_lifecycle"):  # utilisera la vraie fonction si Nassim l'ajoute
        return job.run_lifecycle(conn, mode, as_of, rules_path)
    conn.commit()  # le job ouvre sa propre connexion : aucune transaction ouverte
    code = job.main([
        "--mode", mode.replace("_", "-"),
        "--as-of", as_of.isoformat(),
        "--rules", str(rules_path),
    ])
    assert code == 0, f"le job a échoué (code {code}), voir la sortie capturée par pytest"
    with conn.cursor() as cur:
        cur.execute("SELECT max(run_id) FROM governance.lifecycle_run")
        run_id = cur.fetchone()[0]
    conn.commit()
    return run_id

RULES_PATH = PROJECT / "config" / "retention_rules.yml"
AS_OF = date(2029, 12, 1)  # horloge de la démo (+3 ans)

MAX_BAD_DATE_PCT = float(os.getenv("QUALITY_MAX_BAD_DATE_PCT", "5"))
STRICT = os.getenv("QUALITY_STRICT") == "1"

# Colonnes attendues de governance.lifecycle_log (contrat, section (c)).
LOG_COLUMNS = {
    "log_id", "run_id", "rule_id", "table_name", "action", "rows_candidate",
    "rows_affected", "rows_skipped_hold", "hold_ids", "rows_skipped_bad_date",
    "legal_reason", "logged_at",
}
PII_COLUMN_NAMES = (
    "first_name", "last_name", "email", "phone", "address",
    "billing_address", "full_name", "name",
)
ORDER_TABLES = {"orders", "order_items", "payments"}
IDENT = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*$")


class QualityWarning(UserWarning):
    """Règle de sévérité « warning » dépassée (non bloquant)."""


# --------------------------------------------------------------------------
# Utilitaires
# --------------------------------------------------------------------------
def load_rules():
    if not RULES_PATH.exists():
        return []
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8")) or []


def ident(name):
    assert IDENT.match(name), f"identifiant SQL suspect : {name}"
    return name


CONN_FIXTURE_NAMES = ("conn", "connection", "db_conn", "pg_conn", "db_connection", "test_db", "db")


@pytest.fixture
def qconn(request):
    """Connexion à shopfast_test : réutilise la fixture du conftest si elle existe,
    sinon se connecte elle-même. Refuse toute autre base que shopfast_test."""
    connection, own = None, False
    for name in CONN_FIXTURE_NAMES:
        try:
            candidate = request.getfixturevalue(name)
        except pytest.FixtureLookupError:
            continue
        if hasattr(candidate, "cursor"):  # c'est bien une connexion psycopg2
            connection = candidate
            break
    if connection is None:
        import psycopg2
        own = True
        try:
            connection = psycopg2.connect(
                host=os.environ.get("PGHOST", "localhost"),
                port=int(os.environ.get("PGPORT", "5432")),
                dbname="shopfast_test",
                user=os.environ.get("PGUSER", "shopfast_admin"),
                password=os.environ.get("PGPASSWORD", "shopfast_admin"),
            )
        except psycopg2.OperationalError as exc:
            pytest.skip(f"base shopfast_test injoignable (docker compose up -d ? conftest ?) : {exc}")
    with connection.cursor() as cur:
        cur.execute("SELECT current_database()")
        db = cur.fetchone()[0]
    connection.commit()
    assert db == "shopfast_test", f"Refus : base '{db}' (attendu shopfast_test)"
    yield connection
    if own:
        connection.close()


@pytest.fixture(autouse=True)
def job_env(monkeypatch):
    """Le job ouvre sa propre connexion : on la dirige vers la base de test."""
    monkeypatch.setenv("PGDATABASE", "shopfast_test")


def active_holds(cur, as_of):
    """(ids clients, ids commandes) sous hold actif à as_of (contrat, section (c))."""
    cur.execute(
        """SELECT scope_type, scope_value FROM governance.legal_hold
           WHERE start_date <= %s AND (end_date IS NULL OR end_date > %s)""",
        (as_of, as_of),
    )
    rows = cur.fetchall()
    customers = [v for t, v in rows if t == "customer"]
    orders = [v for t, v in rows if t == "order"]
    return customers, orders


def due(date_sql, starts):
    """Condition SQL « horloge + durée < as_of » (strict). 2 paramètres : period, as_of."""
    if starts == "end_of_fiscal_year":
        # année fiscale = année civile (à aligner sur policy/retention_schedule.md)
        base = f"(date_trunc('year', {date_sql}) + interval '1 year' - interval '1 day')::date"
    else:
        base = f"({date_sql})"
    return f"({base} + %s::interval) < %s::date"


LAST_ACTIVITY = """GREATEST(
    governance.safe_date(c.signup_date),
    (SELECT max(governance.safe_date(o.order_date)) FROM raw.orders o
      WHERE o.customer_id::text = c.customer_id::text),
    (SELECT max(governance.safe_date(s.created_at)) FROM raw.support_tickets s
      WHERE s.customer_id::text = c.customer_id::text))"""


def remaining_expired(cur, rule, as_of, holds):
    """Clés des lignes expirées hors hold qui n'auraient PAS dû rester après un execute."""
    table, key = ident(rule["table"]), ident(rule["key"])
    short = table.split(".")[-1]
    clock, period = rule["clock"], rule["period"]
    starts = rule.get("starts", "event")
    link = rule.get("customer_link", "none")
    held_customers, held_orders = holds

    joins = ""
    pieces = []  # (sql, params)

    if clock == "last_activity":
        sub = (
            "SELECT c.customer_id::text FROM raw.customers c "
            "WHERE governance.safe_date(c.signup_date) IS NOT NULL AND "
            + due(LAST_ACTIVITY, starts)
        )
        pieces.append((f"t.customer_id::text IN ({sub})", [period, as_of]))
    elif clock.count(".") >= 2:  # horloge portée par la table parent (ex. raw.orders.order_date)
        parent, column = clock.rsplit(".", 1)
        ident(parent)
        joins = f"JOIN {parent} p ON p.order_id::text = t.order_id::text"
        d = f"governance.safe_date(p.{ident(column)})"
        pieces.append((f"{d} IS NOT NULL AND " + due(d, starts), [period, as_of]))
    else:
        d = f"governance.safe_date(t.{ident(clock)})"
        pieces.append((f"{d} IS NOT NULL AND " + due(d, starts), [period, as_of]))

    # Le legal hold protège tout, sauf la suppression marketing (procédure O6).
    if rule["category"] != "marketing_list":
        if link == "customer_id":
            pieces.append(("t.customer_id::text <> ALL(%s::text[])", [held_customers]))
        elif link == "via raw.orders":
            pieces.append((
                "NOT EXISTS (SELECT 1 FROM raw.orders o WHERE o.order_id::text = t.order_id::text "
                "AND o.customer_id::text = ANY(%s::text[]))", [held_customers]))
        if short in ORDER_TABLES:
            pieces.append(("t.order_id::text <> ALL(%s::text[])", [held_orders]))

    action = rule["action"]
    if action == "anonymise":
        cols = [ident(c) for c in rule["columns"]]
        still = " OR ".join(f"(t.{c} IS NOT NULL AND btrim(t.{c}::text) <> '')" for c in cols)
        pieces.append((f"({still})", []))
    elif action == "archive":
        target = ident(rule["archive_to"])
        pieces.append((f"t.{key}::text NOT IN (SELECT {key}::text FROM {target})", []))

    where = " AND ".join(f"({sql})" for sql, _ in pieces)
    params = [p for _, ps in pieces for p in ps]
    cur.execute(f"SELECT DISTINCT t.{key}::text FROM {table} t {joins} WHERE {where}", params)
    return [r[0] for r in cur.fetchall()]


def count_remaining(conn, rules, as_of):
    with conn.cursor() as cur:
        holds = active_holds(cur, as_of)
        result = {r["rule_id"]: remaining_expired(cur, r, as_of, holds) for r in rules}
    conn.commit()
    return result


# --------------------------------------------------------------------------
# QR1 — aucune ligne expirée hors hold après un execute (critique, DPO)
# --------------------------------------------------------------------------
def test_qr1_no_expired_row_after_execute(qconn):
    conn = qconn
    rules = [r for r in load_rules() if r.get("action") in {"delete", "anonymise", "archive"}]
    assert rules, f"aucune règle chargée depuis {RULES_PATH}"

    before = count_remaining(conn, rules, AS_OF)
    assert sum(len(v) for v in before.values()) > 0, (
        "test vide : aucune ligne expirée avant le run, vérifier les données de test"
    )

    run_lifecycle(conn, "execute", AS_OF, str(RULES_PATH))
    conn.commit()

    after = count_remaining(conn, rules, AS_OF)
    failures = {rid: keys[:5] for rid, keys in after.items() if keys}
    assert not failures, (
        "QR1 violée : lignes expirées (hors hold, dates lisibles) encore présentes. "
        f"Exemples de clés par règle : {failures}"
    )


# --------------------------------------------------------------------------
# QR2 — aucune PII dans governance.lifecycle_log (critique, Kevin)
# --------------------------------------------------------------------------
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\s.-]?){9,}(?!\d)")
LONG_DIGITS_RE = re.compile(r"\d{9,}")
HOLD_ID_RE = re.compile(r"^H-\d+$")


def test_qr2_log_columns_match_contract(qconn):
    conn = qconn
    with conn.cursor() as cur:
        cur.execute(
            """SELECT column_name FROM information_schema.columns
               WHERE table_schema = 'governance' AND table_name = 'lifecycle_log'"""
        )
        cols = {r[0] for r in cur.fetchall()}
    conn.commit()
    assert cols == LOG_COLUMNS, (
        f"colonnes en trop : {sorted(cols - LOG_COLUMNS)} · manquantes : {sorted(LOG_COLUMNS - cols)}"
    )


def test_qr2_no_pii_in_lifecycle_log(qconn):
    conn = qconn
    # 1) Valeurs PII réelles, relevées AVANT les runs (elles auront disparu après).
    pii_values = set()
    with conn.cursor() as cur:
        cur.execute(
            """SELECT column_name FROM information_schema.columns
               WHERE table_schema = 'raw' AND table_name = 'customers'
                 AND column_name = ANY(%s)""",
            (list(PII_COLUMN_NAMES),),
        )
        pii_cols = [r[0] for r in cur.fetchall()]
        for col in pii_cols:
            cur.execute(f"SELECT DISTINCT {ident(col)} FROM raw.customers")
            pii_values |= {v.strip() for (v,) in cur.fetchall() if v and len(v.strip()) >= 4}
    conn.commit()
    assert pii_values, "aucune valeur PII relevée : le test serait vide"

    # 2) Un dry-run puis un execute.
    run_lifecycle(conn, "dry-run", AS_OF, str(RULES_PATH))
    conn.commit()
    run_lifecycle(conn, "execute", AS_OF, str(RULES_PATH))
    conn.commit()

    # 3) Lecture de toutes les valeurs texte du journal.
    with conn.cursor() as cur:
        cur.execute("SELECT rule_id, table_name, action, legal_reason, hold_ids FROM governance.lifecycle_log")
        rows = cur.fetchall()
    conn.commit()
    assert rows, "lifecycle_log est vide après les runs"

    texts, hold_ids = [], []
    for rule_id, table_name, action, legal_reason, holds in rows:
        texts += [t for t in (rule_id, table_name, action, legal_reason) if t]
        hold_ids += list(holds or [])
    texts += hold_ids
    blob = "\n".join(texts)

    leaks = [v for v in pii_values if re.search(r"\b" + re.escape(v) + r"\b", blob, re.IGNORECASE)]
    assert not leaks, f"QR2 violée : {len(leaks)} valeur(s) PII retrouvée(s) dans le journal"
    assert not EMAIL_RE.search(blob), "QR2 violée : une adresse e-mail est dans le journal"
    assert not PHONE_RE.search(blob) and not LONG_DIGITS_RE.search(blob), (
        "QR2 violée : un numéro (téléphone / carte) est dans le journal"
    )
    bad_holds = [h for h in hold_ids if not HOLD_ID_RE.match(h)]
    assert not bad_holds, f"hold_ids doit contenir uniquement des ids de type H-001 : {bad_holds}"


# --------------------------------------------------------------------------
# QR3 — % de dates illisibles par table (warning, Noah)
# --------------------------------------------------------------------------
def evaluate_bad_date_rate(total, bad, threshold_pct):
    """Renvoie (pourcentage, 'ok' | 'warning'). Table vide = 0 %."""
    pct = 100.0 * bad / total if total else 0.0
    return pct, ("warning" if pct > threshold_pct else "ok")


def test_qr3_threshold_logic():
    assert evaluate_bad_date_rate(100, 5, 5.0) == (5.0, "ok")        # pile au seuil : ok
    assert evaluate_bad_date_rate(100, 6, 5.0)[1] == "warning"
    assert evaluate_bad_date_rate(0, 0, 5.0) == (0.0, "ok")


def own_date_rules():
    """Règles dont l'horloge est une colonne de la table elle-même (une par table)."""
    seen, out = set(), []
    for r in load_rules():
        c = r.get("clock", "")
        if c != "last_activity" and "." not in c and r["table"] not in seen:
            seen.add(r["table"])
            out.append(r)
    return out


def test_qr3_unreadable_date_rate(qconn):
    conn = qconn
    rules = own_date_rules()
    assert rules, f"aucune règle à horloge propre dans {RULES_PATH}"
    report = []
    with conn.cursor() as cur:
        for r in rules:
            t, col = ident(r["table"]), ident(r["clock"])
            cur.execute(
                f"""SELECT count(*),
                           count(*) FILTER (WHERE NULLIF(btrim({col}), '') IS NULL
                                            OR governance.safe_date({col}) IS NULL)
                    FROM {t}"""
            )
            total, bad = cur.fetchone()
            pct, status = evaluate_bad_date_rate(total, bad, MAX_BAD_DATE_PCT)
            if status == "warning":
                report.append(f"{t}.{col}: {bad}/{total} illisibles ({pct:.1f} % > {MAX_BAD_DATE_PCT} %)")
    conn.commit()
    if report:
        msg = "QR3 (warning) : " + " ; ".join(report)
        if STRICT:
            pytest.fail(msg)
        warnings.warn(msg, QualityWarning)


def test_qr3_job_reports_unreadable_dates(qconn):
    conn = qconn
    """Cohérence : une table avec dates illisibles doit les signaler dans le log."""
    rules = own_date_rules()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO raw.orders (order_id, customer_id, order_date, total_amount_eur) "
            "VALUES ('BAD1', '3', '', '10.00')"
        )
    conn.commit()
    with conn.cursor() as cur:
        bad_by_rule = {}
        for r in rules:
            t, col = ident(r["table"]), ident(r["clock"])
            cur.execute(
                f"""SELECT count(*) FROM {t}
                    WHERE NULLIF(btrim({col}), '') IS NULL OR governance.safe_date({col}) IS NULL"""
            )
            bad_by_rule[r["rule_id"]] = cur.fetchone()[0]
    conn.commit()
    assert any(bad_by_rule.values()), "the order with an empty date was not inserted"

    run_id = run_lifecycle(conn, "dry-run", AS_OF, str(RULES_PATH))
    conn.commit()
    with conn.cursor() as cur:
        cur.execute(
            """SELECT rule_id, COALESCE(sum(rows_skipped_bad_date), 0)
               FROM governance.lifecycle_log WHERE run_id = %s GROUP BY rule_id""",
            (run_id,),
        )
        skipped = dict(cur.fetchall())
    conn.commit()
    silent = [rid for rid, bad in bad_by_rule.items() if bad > 0 and skipped.get(rid, 0) == 0]
    assert not silent, f"le job ne signale pas les dates illisibles pour : {silent}"
