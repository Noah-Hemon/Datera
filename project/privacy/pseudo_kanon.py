
"""
CTP 4 - Exercise 3: Pseudonymisation is not anonymisation.

Part A:
- Demonstrate why an unsalted SHA-256 hash of an email is vulnerable.
- Use HMAC-SHA256 with a secret key to prevent dictionary attacks
  by an attacker who does not possess the key.

Part B:
- Measure k-anonymity of quasi-identifiers.
- Generalise postal code and birth year.
- Suppress groups with k < 5.
"""

import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path

import pandas as pd


# ---------- PATHS ----------

ROOT = Path(__file__).resolve().parents[2]

CUSTOMERS_FILE = ROOT / "shopfast-kit" / "data" / "customers.csv"
MARKETING_FILE = ROOT / "shopfast-kit" / "data" / "marketing_campaign_export.csv"

c = pd.read_csv(CUSTOMERS_FILE, dtype=str).drop_duplicates()

c["email"] = c["email"].str.strip().str.lower()
c = c[c["email"].notna() & (c["email"] != "")].copy()


# ---------- PART A: PSEUDONYMISATION ----------

# A1: Unsalted SHA-256 (vulnerable)
c["email_sha256"] = c["email"].map(
    lambda e: hashlib.sha256(e.encode()).hexdigest()
)

# HMAC-SHA256 with a secret key
SECRET = os.environ.get("SHOPFAST_HMAC_KEY", "").encode()

if not SECRET:
    SECRET = secrets.token_bytes(32)
    print(
        "WARNING: SHOPFAST_HMAC_KEY not set. "
        "Using a temporary random key. "
        "Pseudonyms will change between runs."
    )

c["email_hmac"] = c["email"].map(
    lambda e: hmac.new(
        SECRET,
        e.encode(),
        hashlib.sha256
    ).hexdigest()
)

# Attacker has a list of emails from the marketing export
leaked = pd.read_csv(MARKETING_FILE, dtype=str)

lookup = {
    hashlib.sha256(e.strip().lower().encode()).hexdigest(): e
    for e in leaked["email"].dropna()
    if e.strip()
}

# A2: Dictionary attack against plain SHA-256
reid_plain = c["email_sha256"].map(lookup).notna().sum()

print(
    f"Part A - re-identified with a list of {len(lookup)} emails: "
    f"plain SHA-256 = {reid_plain}"
)

# Same attack against HMAC
reid_hmac = c["email_hmac"].map(lookup).notna().sum()

print(
    f"Part A - same attack on HMAC-SHA256 = {reid_hmac}"
)

print(
    "Explanation: an attacker can calculate SHA-256 hashes "
    "of known emails, but cannot reproduce HMAC hashes "
    "without knowing the secret key."
)


# ---------- PART B: K-ANONYMITY ----------

# Extract birth year
def extract_birth_year(value):
    if pd.isna(value):
        return None

    match = re.search(r"(\d{4})", str(value))

    if match:
        return int(match.group(1))

    return None


c["birth_year"] = c["birth_date"].map(extract_birth_year)

# Original quasi-identifiers
qi = ["postal_code", "birth_year", "loyalty_tier"]

k = c.groupby(qi, dropna=False)["customer_id"].transform("count")

print(
    f"Part B - {(k == 1).sum()} of {len(c)} rows "
    f"are unique (k=1) on {qi} = {(k == 1).mean():.0%}"
)


# ---------- K-ANONYMITY REPORT ----------

def k_report(df, cols, label):
    """
    Calculate k-anonymity for each row.

    dropna=False ensures that missing values are counted
    as a group rather than ignored.
    """

    k = df.groupby(cols, dropna=False)["customer_id"].transform("count")

    print(
        f"{label:<34} "
        f"k=1: {(k == 1).sum():>4} ({(k == 1).mean():.0%})   "
        f"k<5: {(k < 5).sum():>4} ({(k < 5).mean():.0%})   "
        f"on {cols}"
    )

    return k


# Clean categorical values
c["loyalty_tier"] = (
    c["loyalty_tier"]
    .str.strip()
    .str.lower()
    .replace("platinium", "platinum")
)

# B1: Generalisation
# Postal code -> department
c["department"] = c["postal_code"].str.strip().str[:2]

# Birth year -> decade
c["birth_decade"] = (c["birth_year"] // 10) * 10

k1 = k_report(
    c,
    ["department", "birth_decade", "loyalty_tier"],
    "B1 department + decade + tier"
)


# B2: Further generalisation
# Department -> country

country_map = {
    "FR": "FR",
    "FRANCE": "FR",
    "FRA": "FR",
    "DE": "DE",
    "GERMANY": "DE",
    "ALLEMAGNE": "DE",
    "DEU": "DE",
    "ES": "ES",
    "SPAIN": "ES",
    "ESPAGNE": "ES",
    "BE": "BE",
    "BELGIUM": "BE",
    "BELGIQUE": "BE",
    "BEL": "BE",
}

c["country_code"] = (
    c["country"]
    .str.strip()
    .str.upper()
    .map(country_map)
)

qi_b2 = ["country_code", "birth_decade", "loyalty_tier"]

k2 = k_report(
    c,
    qi_b2,
    "B2 country + decade + tier"
)


# B3: Suppression of groups with k < 5

export = c.loc[k2 >= 5, qi_b2].copy()

lost = len(c) - len(export)

if not export.empty:
    min_k = int(
        export.groupby(qi_b2, dropna=False).size().min()
    )
else:
    min_k = 0

print(
    f"B3 suppress k<5: kept {len(export)} rows, "
    f"lost {lost} ({lost / len(c):.0%}); "
    f"min k in export = {min_k}"
)


# ---------- FINAL SUMMARY ----------

print("\n========== FINAL SUMMARY ==========")

print(f"Customers analysed: {len(c)}")

print(f"SHA-256 re-identification: {reid_plain}")
print(f"HMAC re-identification: {reid_hmac}")

print(f"Rows with k >= 5: {len(export)}")
print(f"Rows suppressed: {lost}")

print("===================================")
