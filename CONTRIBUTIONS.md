# Contributions

## Antoine - Owner & Lead

Role: Owner & Lead (scope, policy, RACI, planning) and data owner of every retention category.
Deliverables:
- `project/CONTRACT.md`: team contract (names of the 7 categories, format of `retention_rules.yml`, `governance` / `finance_archive` / aggregate tables, job interface, how the job reads the ShopFast data), realigned with the code at the end.
- `project/policy/retention_schedule.md`: retention schedule (period, clock start, legal basis, action per category), shared rules, and an "expected outcome" annex for today / +2 years / +3 years that the tests were written from.
- `project/config/retention_rules.yml`: rule_id, category, period, starts, action, legal_basis and owner fields of the 7 rules R01 to R07.
- `project/policy/legal_hold_procedure.md` and `project/policy/raci.md`: legal hold rule (valid reasons, DPO as sole approver, scope, review every 6 months) and RACI with exactly one A per row.
- `project/README.md`: roles, setup from a fresh laptop, how to run the demo.
- `project/demo.py`: 6-step live demo (tests, backlog, legal hold, dry-run and execute at +3 years, evidence report)

## Noah - Steward

Rôle : Steward (relier les tables et colonnes aux catégories de conservation, documentation).
Livrables (`project/mapping/`) : inventaire des données (repris du CM2), `retention_map.csv` (chaque table/colonne avec sa catégorie, son horloge, son lien au client et son action), `date_quality_findings.md` (formats des dates d'horloge), `expected_counts.md` (ce que le job doit trouver aujourd'hui, à +2 et +3 ans), glossaire des 5 termes, matrice de classification (reprise du CTP4 + tables governance, finance_archive et l'agrégat anonyme), dictionnaire de `governance.lifecycle_log`. Dans `config/retention_rules.yml` : les champs table, key, clock, customer_link, columns et archive_to des 7 règles.
Décisions : les dates ambiguës sont lues selon leur séparateur (`/` = jour en premier, `-` = mois en premier), vérifié sur toutes les dates où on peut trancher ; les comptes attendus ont été recoupés par deux méthodes (requête SQL et calcul sur les CSV).
PR : #3.

## Nassim - Custodian

Rôle : Custodian (pipeline, base de données, accès, planification).
Livrables : `project/db/` : schéma de gouvernance (`legal_hold`, `lifecycle_run`, `lifecycle_log`, archive `finance_archive.*`), fonction `safe_date()`, droits d'accès (RBAC), script de legal hold de démo. `project/lifecycle/` : `lifecycle.py` (job dry-run / execute avec `--as-of`), `rules.py` (validation du YAML), `SCHEDULING.md` (cron et Planificateur Windows).
Décisions : le job ne supprime jamais une ligne à la date illisible ou sous legal hold approuvé par le DPO, il la compte dans le log ; le dry-run annule les données mais garde la trace du run ; l'execute tourne en une seule transaction avec un contrôle final ; aucune donnée personnelle dans `lifecycle_log` ; l'archive ne contient jamais `card_last4`.
PR : #...

## Kevin - Quality & Privacy

Rôle : Quality & Privacy.
Livrables prévus : agrégat anonyme k ≥ 5 des ventes conservées, tests de purge / legal hold / dry-run, rapport de preuves pour l'auditeur, 3 règles qualité avec tests.
