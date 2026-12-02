# Règles qualité — cycle de vie des données (Topic 9)

Propriétaire du document : Kevin (Quality & Privacy) · Version : 0.1
Tests associés : [`../tests/test_quality_rules.py`](../tests/test_quality_rules.py)

Ces 3 règles sont contrôlées automatiquement par `pytest` sur la base de test `shopfast_test` (jamais sur la base de démo). Chaque règle a un **owner** (la personne qui répond de la règle) et une **sévérité**.

| Sévérité | Sens | Effet dans les tests |
|---|---|---|
| **critique** | Une violation = une non-conformité (donnée gardée à tort, PII exposée). | Le test **échoue** (rouge), la PR ne passe pas. |
| **warning** | Une dérive à surveiller, pas un blocage. | Le test **émet un avertissement** et reste vert (mettre `QUALITY_STRICT=1` pour le rendre bloquant). |

## Vue d'ensemble

| ID | Règle | Dimension | Sévérité | Owner | Test |
|---|---|---|---|---|---|
| **QR1** | Après un `execute`, aucune ligne expirée ne reste en base, sauf si elle est sous legal hold actif (ou date illisible). | Conformité / actualité | **Critique** | DPO | `test_qr1_no_expired_row_after_execute` |
| **QR2** | Aucune donnée personnelle dans `governance.lifecycle_log`. | Confidentialité | **Critique** | Kevin | `test_qr2_no_pii_in_lifecycle_log` (+ 2 tests de structure) |
| **QR3** | Le % de dates illisibles par table reste sous un seuil. | Validité / complétude | **Warning** | Noah | `test_qr3_unreadable_date_rate` (+ cohérence avec le log) |

## QR1 — Aucune ligne expirée hors hold après un execute

- **Énoncé** : après `run_lifecycle(..., mode="execute", as_of=2029-12-01)`, pour chaque règle du YAML, aucune ligne avec `horloge + durée < as_of` ne reste, sauf :
  - les lignes sous **legal hold actif** à la date `as_of` (un hold client protège aussi ses commandes, paiements et tickets ; le marketing n'est **jamais** protégé, voir la procédure de hold) ;
  - les lignes dont la **date est illisible** (jamais supprimées, comptées dans `rows_skipped_bad_date`).
- **Ce que « rien ne reste » veut dire selon l'action** : `delete` → la ligne n'existe plus ; `anonymise` → les colonnes visées sont NULL ; `archive` → la ligne est présente dans la table `archive_to`.
- **Seuil** : 0 ligne. Aucune tolérance.
- **Si ça échoue** : le job a laissé une donnée expirée en base → bug du job (Nassim) ou règle mal liée à sa table (Noah). Le DPO est prévenu.
- **Garde-fou anti-test vide** : le test vérifie d'abord qu'il y avait bien des lignes expirées **avant** le run (sinon il passerait trivialement).
- **Expiration stricte** (contrat) : une ligne pile à `horloge + durée = as_of` n'est **pas** expirée.

## QR2 — Aucune PII dans `lifecycle_log`

- **Énoncé** : le journal ne contient que des ids, des compteurs et des noms de règles. Jamais de nom, e-mail, téléphone, adresse, ni de valeur de carte.
- **Contrôles** :
  1. la liste des colonnes de `lifecycle_log` est **exactement** celle du contrat (pas de colonne `customer_id`, `email`… ajoutée) ;
  2. les valeurs PII réelles de `raw.customers` (noms, e-mail, téléphone, adresse), relevées **avant** les runs, n'apparaissent dans **aucune** colonne texte du journal après un dry-run et un execute ;
  3. aucune valeur ne ressemble à un e-mail, un numéro de téléphone ou une suite de 9 chiffres ou plus ;
  4. `hold_ids` contient seulement des identifiants de la forme `H-001`.
- **Seuil** : 0 occurrence.
- **Si ça échoue** : on supprime immédiatement la donnée fautive du log et on corrige le job (Nassim). Kevin vérifie qu'aucune copie ne reste dans les rapports de `evidence/`.

## QR3 — Taux de dates illisibles sous un seuil

- **Énoncé** : pour chaque table dont la règle lit une colonne de date, la part de lignes à date **vide ou illisible** (`governance.safe_date()` renvoie NULL) reste sous **5 %** (réglable : variable `QUALITY_MAX_BAD_DATE_PCT`).
- **Pourquoi** : une date illisible bloque la suppression (« en cas de doute, on garde »). Trop de dates illisibles = la rétention ne s'applique plus à une partie de la table, donc ShopFast garde de nouveau « tout pour toujours ».
- **Mesure** : `100 × lignes (date vide ou safe_date = NULL) / lignes totales`, par table.
- **Contrôle de cohérence** : si une table contient des dates illisibles, le job doit le **signaler** (`rows_skipped_bad_date > 0` dans le log de la règle). Il ne doit pas les ignorer en silence.
- **Sévérité warning** : on avertit, on ne bloque pas. Noah (Steward) décide s'il faut ajouter un format dans `safe_date()` ou corriger la source.
- **Données du cours** : `order_date` a 11 valeurs vides ; `signup_date` a 303 formats mélangés, normalement tous lus par `safe_date()` grâce à la liste de formats de Noah (S4).

## Lancer les contrôles

```bash
# base de test uniquement (PGDATABASE=shopfast_test)
pytest project/tests/test_quality_rules.py -v

# rendre le warning QR3 bloquant
QUALITY_STRICT=1 pytest project/tests/test_quality_rules.py -v

# changer le seuil de QR3 (en %)
QUALITY_MAX_BAD_DATE_PCT=2 pytest project/tests/test_quality_rules.py -v
```
