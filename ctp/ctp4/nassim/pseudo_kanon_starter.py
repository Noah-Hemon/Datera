"""CTP 4 - Exercise 3 STARTER: pseudonymisation is not anonymisation.
Part A: an UNSALTED hash of an email can be reversed by anyone who has a list of emails.
Part B: k-anonymity of a 'harmless' export (postal code + birth year + tier).
"""
import hashlib, hmac
import os
import secrets
import pandas as pd

c = pd.read_csv("../shopfast-kit/data/customers.csv", dtype=str).drop_duplicates()
c["email"] = c["email"].str.strip().str.lower()
c = c[c["email"].notna()]

# ---------- Part A ----------
c["email_sha256"] = c["email"].map(lambda e: hashlib.sha256(e.encode()).hexdigest())          # what a junior engineer ships
# TODO A1: create c["email_hmac"] with hmac.new(SECRET, email, hashlib.sha256) - SECRET is a key kept outside Git
secret_from_env = os.environ.get("SHOPFAST_HMAC_SECRET")
if secret_from_env:
    SECRET = secret_from_env.encode("utf-8")
else:
    SECRET = secrets.token_bytes(32)
    print("SHOPFAST_HMAC_SECRET is unset; using a random key for this run only.")
c["email_hmac"] = c["email"].map(
    lambda e: hmac.new(SECRET, e.encode("utf-8"), hashlib.sha256).hexdigest()
)

leaked = pd.read_csv("../shopfast-kit/data/marketing_campaign_export.csv", dtype=str)  # attacker has a list of emails
lookup = {hashlib.sha256(e.strip().lower().encode()).hexdigest(): e for e in leaked["email"].dropna()}
plain_matches = c["email_sha256"].isin(lookup)
reid_plain_rows = int(plain_matches.sum())
reid_plain_hashes = c.loc[plain_matches, "email_sha256"].nunique()
print(
    f"Part A1 - {len(lookup)} leaked emails matched "
    f"{reid_plain_hashes} distinct SHA-256 hashes across {reid_plain_rows} customer rows"
)
# TODO A2: try the same attack on email_hmac. How many people can the attacker re-identify now? Why?
hmac_lookup = set(lookup.keys())
reid_hmac = c["email_hmac"].map(lambda digest: digest in hmac_lookup).sum()
print(
    f"Part A2 - HMAC values matching the leaked plain-SHA-256 lookup "
    f"(attacker has no HMAC key): {reid_hmac}"
)

# ---------- Part B ----------
import re
c["birth_year"] = c["birth_date"].map(lambda v: int(re.search(r"(\d{4})", str(v)).group(1)) if re.search(r"(\d{4})", str(v)) else None)
qi = ["postal_code", "birth_year", "loyalty_tier"]          # quasi-identifiers of a 'harmless' export
k = c.groupby(qi)["customer_id"].transform("count")       # k = size of the group each row belongs to

unique_count = int((k == 1).sum())
print(f"Part B - {unique_count} of {len(c)} rows ({unique_count / len(c):.1%}) are unique (k=1) on {qi}")

# TODO B1: generalise - postal code -> 2-digit department, birth year -> decade. Recompute k. Enough?
c["department"] = c["postal_code"].str.strip().str[:2]
c["birth_decade"] = (c["birth_year"] // 10 * 10).astype("Int64")
qi_b1 = ["department", "birth_decade", "loyalty_tier"]
k_b1 = c.groupby(qi_b1, dropna=False)["customer_id"].transform("count")
unique_b1 = int((k_b1 == 1).sum())
print(f"Part B1 - {unique_b1} of {len(c)} rows ({unique_b1 / len(c):.1%}) remain unique (k=1) on {qi_b1}")

# TODO B2: generalise more (country instead of department) until k >= 5 for most rows
c["country_code"] = c["country"].str.strip().str.upper().replace({
    "FRANCE": "FR", "FRA": "FR",
    "GERMANY": "DE", "ALLEMAGNE": "DE", "DEU": "DE",
    "SPAIN": "ES", "ESPAGNE": "ES", "ESP": "ES",
    "BELGIUM": "BE", "BELGIQUE": "BE", "BEL": "BE",
})
qi_b2 = ["country_code", "birth_decade", "loyalty_tier"]
k_b2 = c.groupby(qi_b2, dropna=False)["customer_id"].transform("count")
under_five = k_b2 < 5
print(f"Part B2 - {int((~under_five).sum())} rows have k >= 5; {int(under_five.sum())} rows have k < 5")

# TODO B3: suppress (remove) the remaining rows with k < 5. How many rows did you lose? Is the export still useful?
suppressed_count = int(under_five.sum())
retained = c.loc[~under_five].copy()
print(
    f"Part B3 - suppressed {suppressed_count} of {len(c)} rows "
    f"({suppressed_count / len(c):.1%}); retained {len(retained)} rows"
)
