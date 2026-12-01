"""Loading and validation of the retention rules file.

The rules file is a YAML list of rules shared by the whole team. This module
only reads and validates it; it never touches the database.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

# Fields every rule must define (the team contract plus the table binding).
REQUIRED_FIELDS = (
    "rule_id",
    "category",
    "table",
    "key",
    "clock",
    "period",
    "action",
    "owner",
)

VALID_ACTIONS = ("delete", "anonymise", "archive")

# "3 years", "13 months", "30 days" (singular or plural, any case).
_PERIOD_RE = re.compile(r"^\s*(\d+)\s*(day|month|year)s?\s*$", re.IGNORECASE)

# Identifiers coming from the YAML will later be inserted into SQL text, so
# they are restricted to plain names. This blocks SQL injection through the
# rules file.
_IDENTIFIER_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
_TABLE_RE = re.compile(r"^[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*$")
_CLOCK_RE = re.compile(
    r"^(?:[a-z_][a-z0-9_]*|[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*)$"
)


class RulesError(Exception):
    """Raised when the rules file is missing, unreadable or invalid."""


@dataclass(frozen=True)
class Rule:
    """One retention rule, validated and normalised."""

    rule_id: str
    category: str
    table: str          # schema-qualified, e.g. "raw.customers"
    key: str            # primary key column of the table
    clock: str          # column (or virtual clock) the retention period starts from
    period_value: int   # e.g. 3
    period_unit: str    # "days", "months" or "years"
    action: str         # "delete", "anonymise" or "archive"
    owner: str
    extra: dict = field(default_factory=dict)  # any additional field from the YAML


def parse_period(text: str) -> tuple[int, str]:
    """Parse a period such as '3 years' into (3, 'years').

    Raises ValueError if the text is not '<number> <day|month|year>[s]'.
    """
    match = _PERIOD_RE.match(str(text))
    if match is None:
        raise ValueError(f"invalid period {text!r}, expected e.g. '3 years' or '13 months'")
    return int(match.group(1)), match.group(2).lower() + "s"


def load_rules(path: Path) -> list[Rule]:
    """Read the rules file at `path` and return the validated rules.

    All problems found in the file are reported together in a single
    RulesError, so they can be fixed in one pass.
    """
    path = Path(path)
    if not path.is_file():
        raise RulesError(f"rules file not found: {path}")

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise RulesError(f"{path}: invalid YAML: {exc}") from exc

    # Accept both a top-level list and a mapping with a "rules" key.
    if isinstance(data, dict):
        data = data.get("rules")
    if not isinstance(data, list) or not data:
        raise RulesError(f"{path}: expected a non-empty list of rules")

    errors: list[str] = []
    rules: list[Rule] = []
    seen_ids: set[str] = set()

    for index, entry in enumerate(data, start=1):
        label = f"rule #{index}"
        if not isinstance(entry, dict):
            errors.append(f"{label}: must be a mapping, got {type(entry).__name__}")
            continue

        rule_id = str(entry.get("rule_id") or "").strip()
        if rule_id:
            label = f"rule {rule_id}"

        missing = [f for f in REQUIRED_FIELDS if entry.get(f) in (None, "")]
        if missing:
            errors.append(f"{label}: missing field(s): {', '.join(missing)}")
            continue

        problems: list[str] = []

        if rule_id in seen_ids:
            problems.append("duplicate rule_id")
        seen_ids.add(rule_id)

        action = str(entry["action"]).strip().lower()
        if action not in VALID_ACTIONS:
            problems.append(f"action must be one of {', '.join(VALID_ACTIONS)}, got {action!r}")

        table = str(entry["table"]).strip()
        if not _TABLE_RE.match(table):
            problems.append(f"table must look like 'schema.table', got {table!r}")

        key = str(entry["key"]).strip()
        if not _IDENTIFIER_RE.match(key):
            problems.append(f"key must be a plain column name, got {key!r}")

        clock = str(entry["clock"]).strip()
        if not (_IDENTIFIER_RE.match(clock) or _CLOCK_RE.match(clock)):
            problems.append(
                f"clock must be a plain column name, last_activity, or a schema.table.column name, got {clock!r}"
            )

        period_value, period_unit = 0, ""
        try:
            period_value, period_unit = parse_period(entry["period"])
        except ValueError as exc:
            problems.append(str(exc))

        if problems:
            errors.extend(f"{label}: {p}" for p in problems)
            continue

        extra = {k: v for k, v in entry.items() if k not in REQUIRED_FIELDS}
        rules.append(
            Rule(
                rule_id=rule_id,
                category=str(entry["category"]).strip(),
                table=table,
                key=key,
                clock=clock,
                period_value=period_value,
                period_unit=period_unit,
                action=action,
                owner=str(entry["owner"]).strip(),
                extra=extra,
            )
        )

    if errors:
        raise RulesError(f"{path}: invalid rules:\n  - " + "\n  - ".join(errors))

    return rules