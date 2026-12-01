"""CTP 4 - Exercise 3 STARTER: pseudonymisation is not anonymisation.
Part A: an UNSALTED hash of an email can be reversed by anyone who has a list of emails.
Part B: k-anonymity of a 'harmless' export (postal code + birth year + tier).
"""
import hashlib, hmac
import pandas as pd

c = pd.read_csv("../shopfast-kit/data/customers.csv", dtype=str).drop_duplicates()
c["email"] = c["email"].str.strip().str.lower()
c = c[c["email"].notna()]

# ---------- Part A ----------
c["email_sha256"] = c["email"].map(lambda e: hashlib.sha256(e.encode()).hexdigest())          # what a junior engineer ships
# TODO A1: create c["email_hmac"] with hmac.new(SECRET, email, hashlib.sha256) - SECRET is a key kept outside Git

import os, secrets
SECRET = os.environ.get("SHOPFAST_HMAC_KEY", "").encode()
if not SECRET:
    SECRET = secrets.token_bytes(32)   # fallback for the exercise only: new key each run -> pseudonyms change every run
    print("SHOPFAST_HMAC_KEY not set: using a random one-off key (pseudonyms will not be stable between runs)")
c["email_hmac"] = c["email"].map(lambda e: hmac.new(SECRET, e.encode(), hashlib.sha256).hexdigest())

leaked = pd.read_csv("../shopfast-kit/data/marketing_campaign_export.csv", dtype=str)  # attacker has a list of emails
lookup = {hashlib.sha256(e.strip().lower().encode()).hexdigest(): e for e in leaked["email"].dropna()}
reid_plain = c["email_sha256"].map(lookup).notna().sum()
print(f"Part A - re-identified with a list of {len(lookup)} emails: plain SHA-256 = {reid_plain}")
# TODO A2: try the same attack on email_hmac. How many people can the attacker re-identify now? Why?
reid_hmac = c["email_hmac"].map(lookup).notna().sum()
print(f"Part A - same attack on HMAC-SHA256 = {reid_hmac}")


# ---------- Part B ----------
import re
c["birth_year"] = c["birth_date"].map(lambda v: int(re.search(r"(\d{4})", str(v)).group(1)) if re.search(r"(\d{4})", str(v)) else None)
qi = ["postal_code", "birth_year", "loyalty_tier"]          # quasi-identifiers of a 'harmless' export
k = c.groupby(qi)["customer_id"].transform("count")       # k = size of the group each row belongs to
print(f"Part B - {int((k == 1).sum())} of {len(c)} rows are unique (k=1) on {qi} = {(k == 1).mean():.0%}")
# TODO B1: generalise - postal code -> 2-digit department, birth year -> decade. Recompute k. Enough?

def k_report(df, cols, label):
    """k per row (dropna=False: a missing value is a group too, not a way to escape the count)."""
    k = df.groupby(cols, dropna=False)["customer_id"].transform("count")
    print(f"{label:<34} k=1: {int((k == 1).sum()):>4} ({(k == 1).mean():.0%})   k<5: {int((k < 5).sum()):>4} ({(k < 5).mean():.0%})   on {cols}")
    return k

# Clean first, otherwise 'Gold'/'gold' or 'France'/'FR' count as different groups and inflate uniqueness.
c["loyalty_tier"] = c["loyalty_tier"].str.strip().str.lower().replace("platinium", "platinum")
c["department"] = c["postal_code"].str.strip().str[:2]
c["birth_decade"] = (c["birth_year"] // 10) * 10
k1 = k_report(c, ["department", "birth_decade", "loyalty_tier"], "B1 department + decade + tier")
# Not enough: most rows are still alone or in groups smaller than 5.
# TODO B2: generalise more (country instead of department) until k >= 5 for most rows
country_map = {"FR": "FR", "FRANCE": "FR", "FRA": "FR", "DE": "DE", "GERMANY": "DE", "ALLEMAGNE": "DE", "DEU": "DE",
               "ES": "ES", "SPAIN": "ES", "ESPAGNE": "ES", "BE": "BE", "BELGIUM": "BE", "BELGIQUE": "BE", "BEL": "BE"}
c["country_code"] = c["country"].str.strip().str.upper().map(country_map)   # unknown/empty -> NaN (its own group)
qi_b2 = ["country_code", "birth_decade", "loyalty_tier"]
k2 = k_report(c, qi_b2, "B2 country + decade + tier")
# 88% of rows now have k >= 5; the rest are rare combos (very old/young decades, missing country).
# TODO B3: suppress (remove) the remaining rows with k < 5. How many rows did you lose? Is the export still useful?
export = c.loc[k2 >= 5, qi_b2]
lost = len(c) - len(export)
print(f"B3 suppress k<5: kept {len(export)} rows, lost {lost} ({lost / len(c):.0%}); "
      f"min k in export = {int(export.groupby(qi_b2, dropna=False).size().min())}")
