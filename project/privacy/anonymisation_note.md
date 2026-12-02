# Pourquoi l'agrégat `analytics.sales_monthly_anon` est anonyme

1. **Aucun identifiant** : la table ne contient que `month`, `country_code`, `n_orders` et `revenue_eur`. Il n'y a ni `customer_id`, ni nom, ni e-mail, ni adresse, ni date de commande précise.
2. **Granularité grossière** : une ligne = un mois × un pays, pas un client ni une commande. On ne peut pas retrouver une personne à partir d'une ligne.
3. **k ≥ 5** : chaque groupe réunit au moins 5 commandes ; les groupes plus petits sont fusionnés dans `country_code = 'OTHER'`, donc aucune ligne ne décrit un petit nombre d'individus.
4. **Pas de retour possible** : après la purge, les lignes sources (`raw`, `analytics.customers`, `analytics.orders`) n'existent plus, donc l'agrégat ne peut être relié à personne. Un croisement avec une autre table n'a rien à croiser.
5. **Conséquence juridique** : une donnée réellement anonyme sort du champ du RGPD, donc ShopFast peut la garder sans limite de durée. Les rapports de ventes survivent à la suppression des clients, qui est le but du sujet.

**Limite connue** : k compte des commandes, pas des clients distincts. Un groupe de 5 commandes d'un seul client resterait peu protecteur. Q3 doit donc vérifier que chaque groupe contient au moins 5 clients distincts (ou le k doit être documenté comme « 5 commandes »). La catégorie produit (bonus B8) ne s'ajoute que si k ≥ 5 reste tenable.
