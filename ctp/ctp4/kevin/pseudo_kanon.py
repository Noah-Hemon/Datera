"""Compare plain email hashes with HMAC and measure k-anonymity."""

import hashlib
import hmac
import os
import re
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT.parent / "shopfast-kit" / "data"
EXPORT_FILE = ROOT / "anonymous_export.csv"
COUNTRY_CODES = {
    "FRANCE": "FR",
    "FRA": "FR",
    "GERMANY": "DE",
    "ALLEMAGNE": "DE",
    "DEU": "DE",
    "SPAIN": "ES",
    "ESPAGNE": "ES",
    "BELGIUM": "BE",
    "BELGIQUE": "BE",
    "BEL": "BE",
}


def year_from_date(value: object) -> float:
    match = re.search(r"(\d{4})", str(value))
    return int(match.group(1)) if match else float("nan")


def group_sizes(frame: pd.DataFrame, columns: list[str]) -> pd.Series:
    return frame.groupby(columns, dropna=False)["customer_id"].transform("size")


def main() -> None:
    secret_text = os.environ.get("SHOPFAST_HMAC_KEY")
    if not secret_text:
        raise RuntimeError(
            "Set SHOPFAST_HMAC_KEY to a secret kept outside the repository before running."
        )
    secret = secret_text.encode("utf-8")
    if len(secret) < 32:
        raise ValueError("SHOPFAST_HMAC_KEY must contain at least 32 UTF-8 bytes.")

    customers = pd.read_csv(DATA_DIR / "customers.csv", dtype=str).fillna("")
    customers = customers.drop_duplicates(subset=["customer_id"], keep="first").copy()
    email_customers = customers[customers["email"].str.strip().ne("")].copy()
    email_customers["email"] = email_customers["email"].str.strip().str.lower()

    email_customers["email_sha256"] = email_customers["email"].map(
        lambda email: hashlib.sha256(email.encode("utf-8")).hexdigest()
    )
    email_customers["email_hmac"] = email_customers["email"].map(
        lambda email: hmac.new(secret, email.encode("utf-8"), hashlib.sha256).hexdigest()
    )

    leaked = pd.read_csv(DATA_DIR / "marketing_campaign_export.csv", dtype=str)
    leaked_emails = leaked["email"].dropna().str.strip().str.lower()
    leaked_emails = leaked_emails[leaked_emails.ne("")]
    plain_lookup = {
        hashlib.sha256(email.encode("utf-8")).hexdigest() for email in leaked_emails
    }
    plain_matches = email_customers["email_sha256"].isin(plain_lookup).sum()
    hmac_matches = email_customers["email_hmac"].isin(plain_lookup).sum()
    print(
        "Part A - leaked email list size "
        f"{len(leaked_emails)}: plain SHA-256 re-identifications={plain_matches}; "
        f"HMAC re-identifications without the key={hmac_matches}"
    )

    customers["birth_year"] = customers["birth_date"].map(year_from_date)
    customers["birth_decade"] = (
        (customers["birth_year"] // 10) * 10
    ).astype("Int64").astype(str).replace("<NA>", "UNKNOWN")
    customers["country_code"] = (
        customers["country"]
        .str.strip()
        .str.upper()
        .replace(COUNTRY_CODES)
        .replace("", "UNKNOWN")
    )
    customers["loyalty_tier"] = (
        customers["loyalty_tier"].str.strip().str.lower().replace("", "UNKNOWN")
    )
    customers["postal_digits"] = customers["postal_code"].str.extract(
        r"(\d+)", expand=False
    ).fillna("UNKNOWN")
    customers["department"] = customers["postal_digits"].str[:2]
    customers.loc[customers["country_code"].ne("FR"), "department"] = (
        customers.loc[customers["country_code"].ne("FR"), "country_code"]
        + "-"
        + customers.loc[customers["country_code"].ne("FR"), "postal_digits"].str[:2]
    )

    initial_columns = ["postal_code", "birth_year", "loyalty_tier"]
    initial_k = group_sizes(customers, initial_columns)
    print(
        f"Part B - {int(initial_k.eq(1).sum())} of {len(customers)} distinct "
        f"customers are unique (k=1) on {initial_columns}."
    )

    for columns in (
        ["department", "birth_decade", "loyalty_tier"],
        ["department", "birth_decade"],
        ["country_code", "birth_decade"],
        ["country_code", "birth_decade", "loyalty_tier"],
    ):
        sizes = group_sizes(customers, columns)
        print(
            f"Generalised {columns}: {int(sizes.lt(5).sum())} rows have k<5."
        )

    final_columns = ["country_code", "birth_decade", "loyalty_tier"]
    final_k = group_sizes(customers, final_columns)
    anonymous_export = customers.loc[final_k.ge(5), final_columns].rename(
        columns={
            "country_code": "country",
            "birth_decade": "birth_decade",
            "loyalty_tier": "loyalty_tier",
        }
    )
    anonymous_export.to_csv(EXPORT_FILE, index=False)
    suppressed = int(final_k.lt(5).sum())
    print(
        f"Suppression on {final_columns}: kept {len(anonymous_export)}, "
        f"suppressed {suppressed}; export saved to {EXPORT_FILE}."
    )


if __name__ == "__main__":
    main()
