# Contributions

## Antoine - Owner & Lead

## Noah - Steward

Rôle : Steward (relier les tables et colonnes aux catégories de conservation, documentation).
Livrables (`project/mapping/`) : inventaire des données (repris du CM2), `retention_map.csv` (chaque table/colonne avec sa catégorie, son horloge, son lien au client et son action), `date_quality_findings.md` (formats des dates d'horloge), `expected_counts.md` (ce que le job doit trouver aujourd'hui, à +2 et +3 ans), glossaire des 5 termes, matrice de classification (reprise du CTP4 + tables governance, finance_archive et l'agrégat anonyme), dictionnaire de `governance.lifecycle_log`. Dans `config/retention_rules.yml` : les champs table, key, clock, customer_link, columns et archive_to des 7 règles.
Décisions : les dates ambiguës sont lues selon leur séparateur (`/` = jour en premier, `-` = mois en premier), vérifié sur toutes les dates où on peut trancher ; les comptes attendus ont été recoupés par deux méthodes (requête SQL et calcul sur les CSV).
PR : #3.

## Nassim - Custodian

## Kevin - Quality & Privacy

Rôle : Quality & Privacy.
Livrables prévus : agrégat anonyme k ≥ 5 des ventes conservées, tests de purge / legal hold / dry-run, rapport de preuves pour l'auditeur, 3 règles qualité avec tests.
