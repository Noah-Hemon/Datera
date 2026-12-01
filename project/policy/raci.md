# ShopFast — RACI for Data Retention & Lifecycle

**R** = does the work · **A** = accountable, decides (**exactly one per row**) · **C** = consulted · **I** = informed

The Owner & Lead is the data owner of every retention category. The DPO is a ShopFast role outside the team.

| Activity | Owner & Lead (Antoine) | DPO | Steward (Noah) | Custodian (Nassim) | Quality & Privacy (Kevin) |
|---|---|---|---|---|---|
| Set the retention period of a category | **A / R** | C | C | I | I |
| Approve the retention schedule and its yearly review | R | **A** | I | I | I |
| Map tables and columns to retention categories | **A** | I | R | C | C |
| Change a rule in `retention_rules.yml` | **A / R** | C | R | C | I |
| Build and maintain the lifecycle job | C | I | C | **A / R** | C |
| Run the job (dry-run nightly, execute monthly) | I | I | I | **A / R** | I |
| Check the purge and produce the evidence report | I | **A** | C | C | R |
| Keep the anonymous aggregate anonymous (k ≥ 5) | C | **A** | C | C | R |
| Request a legal hold | **A / R** | C | I | I | I |
| Approve, review or lift a legal hold | C | **A / R** | I | I | I |
| Apply a legal hold in the database | I | **A** | I | R | I |
