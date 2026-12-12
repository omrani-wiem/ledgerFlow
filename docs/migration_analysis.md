# Analyse du reporting existant et plan de migration BW → Datasphere

Ce document correspond aux deux premières missions de l'offre : *analyser le reporting et les besoins métier
existants* et *recréer le modèle de données dans SAP Datasphere*. Aucun système SAP n'a été utilisé pour
produire ce projet : le « reporting existant » est la base legacy simulée (`generate_source.py`) et le
modèle cible est spécifié dans `datasphere/model.yaml`, validé automatiquement contre le Data Warehouse
(`python -m ledgerflow model`).

## 1. Besoins métier recensés

| Profil | Questions auxquelles le reporting doit répondre | Page de la story |
|---|---|---|
| Direction financière | Quel est le CA, la marge, le résultat ? Où va-t-on dans les 6 prochains mois ? | Synthèse, Prévisions |
| Contrôle de gestion | Quels écarts entre réalisé et budget, par mois, département, catégorie ? | Réalisé vs budget |
| Responsables de département | Mes dépenses respectent-elles le budget ? Quels fournisseurs pèsent le plus ? | Dépenses |
| Équipe data / migration | Les chiffres migrés sont-ils identiques à l'ancien système ? | Qualité de la migration |

## 2. Catalogue d'indicateurs

| Indicateur | Définition | Mesure du modèle |
|---|---|---|
| Chiffre d'affaires | Somme des montants nets HT des factures | `net_revenue` |
| Coût des ventes | Quantité × coût unitaire du produit | `cogs` |
| Marge | CA net − coût des ventes | `margin` |
| Taux de marge | Marge / CA net | `margin_pct` (calculée) |
| Remise moyenne | (CA brut − CA net) / CA brut | `avg_discount_pct` (calculée) |
| Dépenses | Somme des dépenses réalisées | `expenses` |
| Résultat opérationnel | Marge − dépenses | vue `vw_monthly_pnl` |
| Écart CA vs budget | CA réalisé − budget CA (en valeur et en %) | `net_revenue`, `budget_revenue` |
| Écart dépenses vs budget | Dépenses − budget (en valeur et en %) | `expenses`, `budget_expenses` |

Granularités : mois pour les budgets, jour pour les ventes et dépenses (agrégées au mois dans les vues).

## 3. Correspondance BW → Datasphere → LedgerFlow

| SAP BW | SAP Datasphere | Dans LedgerFlow |
|---|---|---|
| Couche source / PSA, DataStore (aDSO) | Tables locales (couche d'entrée) | Tables `factures`, `depenses`, `budgets`... de la base legacy |
| Transformations et DTP | Data flows / transformation flows / vues SQL | `etl.py` (nettoyage, clés, marge) |
| InfoObject caractéristique | Dimension et ses attributs | `dim_*` |
| Hiérarchie d'InfoObject | Hiérarchie de dimension | `hierarchies` dans `model.yaml` |
| InfoCube / aDSO de reporting | Fact view avec associations vers les dimensions | `fact_*` et associations |
| Indicateur (key figure) | Mesure (agrégation SUM...) | `measures` |
| CompositeProvider | Vue graphique ou SQL (jointures, unions) | `sql/views/*.sql` (`vw_sac_*`, `vw_monthly_pnl`...) |
| Requête BEx (indicateurs calculés, variables) | Analytic Model (mesures calculées, variables) | `analytic_models` |
| Chaîne de processus | Task chain | DAG Airflow `ledgerflow_daily` |
| Autorisations d'analyse | Contrôles d'accès aux données | Hors périmètre |

## 4. Rejouer le modèle dans SAP Datasphere

À faire sur un tenant d'essai ; les libellés exacts de l'interface peuvent varier selon la version.

1. Créer un espace et y importer les CSV de `exports/sac/` en tables locales (`dim_*`, `fact_*`).
2. Créer une vue de dimension par `dim_*` (usage sémantique *Dimension*, clé = `key` du YAML, hiérarchies
   selon `hierarchies`).
3. Créer une vue de fait par `fact_*` (usage sémantique *Fact*), y associer les dimensions listées dans
   `associations`, et déclarer les mesures de `measures`.
4. Créer les quatre modèles analytiques (`FIN_SALES`, `FIN_EXPENSES`, `FIN_EXPENSE_BUDGET`,
   `FIN_REVENUE_BUDGET`) avec leurs mesures calculées et variables (`P_YEAR`...).
5. Recetter : les totaux affichés doivent égaler ceux de `reports/finance_dashboard.html` (même données,
   mêmes définitions).

## 5. Comparer les performances BW et Datasphere

`python -m ledgerflow benchmark` compare 4 requêtes métier équivalentes entre l'ancien système et le
Data Warehouse (médiane de 7 exécutions après chauffe, statistiques à jour des deux côtés). C'est une
**approximation** : la base legacy est un système relationnel simulé, pas un vrai SAP BW. Sur PostgreSQL le
DWH est 1,9× à 2,9× plus rapide sur 3 requêtes sur 4 ; sur SQLite il n'y a pas de gain (voir README).

Pour une vraie comparaison sur SAP, garder le même protocole : mêmes 4 requêtes métier (CA mensuel par
catégorie, top clients, CA annuel par catégorie et segment, dépenses vs budget), plusieurs exécutions,
premier passage (cache froid) noté à part, médiane retenue, et vérification que les résultats sont
identiques avant de comparer les temps.
