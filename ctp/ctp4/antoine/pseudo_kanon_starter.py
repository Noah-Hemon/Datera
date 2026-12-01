"""CTP 4 - Exercise 3 STARTER: pseudonymisation is not anonymisation.
Part A: an UNSALTED hash of an email can be reversed by anyone who has a list of emails.
Part B: k-anonymity of a 'harmless' export (postal code + birth year + tier).
"""
import hashlib, hmac
import os, secrets
import pandas as pd

c = pd.read_csv("../shopfast-kit/data/customers.csv", dtype=str).drop_duplicates()
c["email"] = c["email"].str.strip().str.lower()
c = c[c["email"].notna()]

# ---------- Part A ----------
c["email_sha256"] = c["email"].map(lambda e: hashlib.sha256(e.encode()).hexdigest())          # what a junior engineer ships
# TODO A1: create c["email_hmac"] with hmac.new(SECRET, email, hashlib.sha256) - SECRET is a key kept outside Git
SECRET = os.environ.get("PSEUDO_SECRET", "").encode() or secrets.token_bytes(32)   # env variable, never in Git
c["email_hmac"] = c["email"].map(lambda e: hmac.new(SECRET, e.encode(), hashlib.sha256).hexdigest())

leaked = pd.read_csv("../shopfast-kit/data/marketing_campaign_export.csv", dtype=str)  # attacker has a list of emails
lookup = {hashlib.sha256(e.strip().lower().encode()).hexdigest(): e for e in leaked["email"].dropna()}
reid_plain = c["email_sha256"].map(lookup).notna().sum()
print(f"Part A - re-identified with a list of {len(lookup)} emails: plain SHA-256 = {reid_plain}")
# TODO A2: try the same attack on email_hmac. How many people can the attacker re-identify now? Why?
reid_hmac = c["email_hmac"].map(lookup).notna().sum()
print(f"Part A - same attack on HMAC: {reid_hmac} re-identified")

# the attacker can only compute plain SHA-256 of the emails he knows. Without the secret key he cannot
# compute HMAC(email), so none of his hashes matches. A plain hash is a public function while an HMAC is not.

# ---------- Part B ----------
import re
c["birth_year"] = c["birth_date"].map(lambda v: int(re.search(r"(\d{4})", str(v)).group(1)) if re.search(r"(\d{4})", str(v)) else None)
qi = ["postal_code", "birth_year", "loyalty_tier"]          # quasi-identifiers of a 'harmless' export
k = c.groupby(qi)["customer_id"].transform("count")       # k = size of the group each row belongs to
print(f"Part B - {int((k == 1).sum())} of {len(c)} rows are unique (k=1) on {qi}")


def report(label, df, cols):
    """Print % unique, % with k<5, min k for a set of quasi-identifiers. Returns k per row."""
    kk = df.groupby(cols, dropna=False)["customer_id"].transform("count")
    print(f"{label}: {int((kk == 1).sum())} unique rows ({(kk == 1).mean():.1%}) | "
          f"{int((kk < 5).sum())} rows with k<5 ({(kk < 5).mean():.1%}) | min k = {int(kk.min())}")
    return kk


# TODO B1: generalise - postal code -> 2-digit department, birth year -> decade. Recompute k. Enough?
c["department"] = c["postal_code"].fillna("").str.strip().str[:2]
c["birth_decade"] = c["birth_year"] // 10 * 10
c["loyalty_tier"] = c["loyalty_tier"].str.strip().str.lower().replace({"platinium": "platinum"})
k1 = report("TODO B1 (department + decade + tier)", c, ["department", "birth_decade", "loyalty_tier"])

# TODO B2: generalise more (country instead of department) until k >= 5 for most rows
COUNTRY = {"FR": "FR", "FRANCE": "FR", "FRA": "FR", "DE": "DE", "GERMANY": "DE", "ALLEMAGNE": "DE", "DEU": "DE",
           "ES": "ES", "SPAIN": "ES", "ESPAGNE": "ES", "BE": "BE", "BELGIUM": "BE", "BELGIQUE": "BE", "BEL": "BE"}
c["country_code"] = c["country"].fillna("").str.strip().str.upper().map(COUNTRY).fillna("??")
qi2 = ["country_code", "birth_decade", "loyalty_tier"]
k2 = report("TODO B2 (country + decade + tier)", c, qi2)

# TODO B3: suppress (remove) the remaining rows with k < 5. How many rows did you lose? Is the export still useful?
export = c[k2 >= 5][qi2].copy()
lost = len(c) - len(export)
print(f"TODO B3 - suppressed {lost} rows ({lost / len(c):.1%}), kept {len(export)}")
export["customer_id"] = 1                                   # dummy column only to recompute k
report("TODO B3 check after suppression", export, qi2)
export.drop(columns="customer_id").to_csv("export_k5.csv", index=False)

# 3 QUESTIONS :
#  1. Anonymous enough when every combination of quasi-identifiers appears >= 5 (better 10) times (k >= 5).
#  2. No direct identifier (name, email, even hashed / HMAC ids) and no free text in the export.
#  3. Re-check k whenever a column is added or a joinable dataset exists: it can bring k back to 1.