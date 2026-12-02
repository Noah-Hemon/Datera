# T9 - Data Retention & Lifecycle (ShopFast)

ShopFast keeps everything forever. This project defines a retention period per data category and
automates archiving, anonymisation or deletion on time, with proof that it was done.

**Success criteria (live demo):** clock +3 years → the right rows are purged or anonymised ·
a legal hold blocks a deletion · the evidence log is ready for an auditor.

## Roles

| Role | Person | Deliverable |
|---|---|---|
| Owner & Lead | Antoine | Retention schedule + legal-hold rule |
| Steward | Noah | Tables and columns mapped to retention categories |
| Custodian | Nassim | Lifecycle job with dry-run and execute modes |
| Quality & Privacy | Kevin | Anonymisation of kept analytics, evidence log, purge tests |

---

## Setup (from a fresh laptop)

**Prerequisites:** Git, Docker Desktop (running), Python **3.12** (3.13 breaks some course packages). Runs on an 8 GB laptop.

1. **Clone the repo**
   ```bash
   git clone https://github.com/Noah-Hemon/Datera.git
   cd Datera
   ```
2. **Start the ShopFast database** (PostgreSQL 16, loads the CSV files into schema `raw`)
   ```bash
   cd shopfast-kit && docker compose up -d && cd ..
   ```
   Login (local training only): host `localhost`, port `5432`, db `shopfast`, user / password `shopfast_admin`.
3. **Create the Python environment**
   ```bash
   python -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   pip install -r project/requirements.txt
   ```
4. **Check the setup:** `python shopfast-kit/check_setup.py` must print READY.
5. **Create the project schemas**, in this order, once after each reset of the database:
   ```bash
   for f in db/00_setup_analytics db/01_governance_schema db/02_date_parsing privacy/anonymise_analytics db/03_rbac; do
     docker exec -i shopfast-db psql -v ON_ERROR_STOP=1 -U shopfast_admin -d shopfast < project/$f.sql
   done
   ```
   Windows (PowerShell), one line per file, same order:
   `Get-Content project\db\00_setup_analytics.sql | docker exec -i shopfast-db psql -v ON_ERROR_STOP=1 -U shopfast_admin -d shopfast`

   | File | Creates |
   |---|---|
   | `db/00_setup_analytics.sql` | Schema `analytics` (typed copies of customers and orders) and the course roles. Run it **only after a reset**: it drops the views |
   | `db/01_governance_schema.sql` | Schemas `governance` (legal holds, runs, log) and `finance_archive` |
   | `db/02_date_parsing.sql` | Function `governance.safe_date()` |
   | `privacy/anonymise_analytics.sql` | Anonymous aggregate `analytics.sales_monthly_anon`, refreshed by the job before each purge |
   | `db/03_rbac.sql` | Access rights: `governance` and `finance_archive` closed to the analyst, marketing, data science and support roles |
6. **Database connection** for the job and the tests (environment variables, defaults in brackets):
   `PGHOST` (`localhost`), `PGPORT` (`5432`), `PGUSER` (`shopfast_admin`), `PGDATABASE` (`shopfast`), and **`PGPASSWORD=shopfast_admin`** (no default: set it).
   ```bash
   export PGPASSWORD=shopfast_admin           # PowerShell: $env:PGPASSWORD="shopfast_admin"
   ```
   The tests create and use their own database `shopfast_test`: they never touch `shopfast`.
7. **Run the tests:** `pytest project/tests`
8. **Scheduling** (nightly dry-run, monthly execute): see [lifecycle/SCHEDULING.md](lifecycle/SCHEDULING.md).

**Reset to a clean database:** `cd shopfast-kit && docker compose down -v && docker compose up -d && cd ..`, then step 5 again.

**Common problems:** port 5432 already used → stop the other PostgreSQL on your machine · `docker` not found → start Docker Desktop · package errors → check that `python --version` is 3.12 · password error → step 6.

---

## Live demo 

```bash
python project/demo.py --reset
```

[demo.py](demo.py) sets the connection variables (defaults of the shopfast-kit container), resets the database to the raw CSV data, then runs the steps one by one (press Enter between steps):

0. `pytest`: every rule is tested, on a separate test database `shopfast_test`
1. Dry-run today: the backlog already past its retention period
2. Legal hold `H-001` on customer `10005`
3. Dry-run at +3 years: counts per rule, database unchanged (compare with [mapping/expected_counts.md](mapping/expected_counts.md))
4. Execute at +3 years: customers deleted, billing identities and orders archived, cards emptied, customer on hold still there, revenue kept anonymously
5. Evidence report for the auditor ([privacy/evidence_report.py](privacy/evidence_report.py)), saved in `evidence/run_<id>_<mode>_<as_of>.md`

Options: without `--reset` it runs on the current database · `--no-pause` runs every step without waiting.

**Plan B:** if the live demo fails, show the outputs and screenshots saved in [evidence/](evidence/) during the rehearsal.
