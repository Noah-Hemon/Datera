# Pourquoi l'agrégat `analytics.sales_monthly_anon` est anonyme

1. **Aucun identifiant** : la table ne contient que `month`, `country`, `orders_count`, `revenue` et `customers_in_group`. Il n'y a ni `customer_id`, ni nom, ni e-mail, ni adresse, ni date de commande précise.
2. **Granularité grossière** : une ligne = un mois × un pays, pas un client ni une commande. On ne peut pas retrouver une personne à partir d'une ligne.
3. **k ≥ 5** : chaque groupe réunit au moins 5 clients distincts (`customers_in_group >= 5`) ; les groupes plus petits sont fusionnés dans `country = 'autre'` (ou dans le pays le plus fréquent du mois), et supprimés s'ils restent sous 5, donc aucune ligne ne décrit un petit nombre d'individus.
4. **Pas de retour possible** : après la purge, les lignes sources (`raw`, `analytics.customers`, `analytics.orders`) n'existent plus, donc l'agrégat ne peut être relié à personne. Un croisement avec une autre table n'a rien à croiser.
5. **Conséquence juridique** : une donnée réellement anonyme sort du champ du RGPD, donc ShopFast peut la garder sans limite de durée. Les rapports de ventes survivent à la suppression des clients, qui est le but du sujet.

**k compte des clients distincts, pas des commandes** : 5 commandes d'un seul client ne suffisent pas à former un groupe. La catégorie produit (bonus B8) ne s'ajoute que si k ≥ 5 reste tenable.
