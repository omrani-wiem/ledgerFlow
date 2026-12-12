# Story SAP Analytics Cloud (spécification) et prévisions

`reports/finance_dashboard.html` (commande `python -m ledgerflow dashboard`) est la maquette fonctionnelle
de cette story : mêmes pages, mêmes mesures, mêmes données. Elle n'est pas un export SAC ; elle sert à
valider les chiffres avant de construire la story, puis à la recetter.

## Source de données

- **Connexion directe** : modèles analytiques Datasphere (voir `docs/migration_analysis.md`).
- **Sans Datasphere** : importer dans SAC les CSV de `exports/sac/` : `vw_sac_sales.csv` et
  `vw_sac_expense.csv` (déjà à plat), `vw_revenue_vs_budget.csv`, `vw_expense_budget_vs_actual.csv`,
  `fact_forecast.csv`.

## Pages

| Page | Contenu | Données |
|---|---|---|
| Synthèse | Cartes CA, taux de marge, dépenses, résultat opérationnel, CA vs budget ; courbe CA et marge par mois ; tableau annuel | `FIN_SALES`, `FIN_EXPENSES` |
| Réalisé vs budget | Courbe réalisé/budget ; barres d'écart mensuel en % ; tableau départements | `FIN_REVENUE_BUDGET`, `FIN_EXPENSE_BUDGET` |
| Dépenses | Barres budget/réalisé par département ; tableau par catégorie ; filtre `P_DEPARTMENT` | `FIN_EXPENSES`, `FIN_EXPENSE_BUDGET` |
| Prévisions | CA et dépenses : réel, prévision, intervalle ; précision des modèles | série mensuelle + `fact_forecast` |
| Qualité de la migration | Journal ETL, rejets par motif | `etl_run_log`, `etl_rejects` |

Filtres globaux : année (`P_YEAR`), catégorie de produit, département. Choisir des couleurs distinctes
pour réalisé (plein) et budget/prévision (pointillé), comme dans la maquette.

## Capacités prédictives

Deux approches, à comparer sur la même base :

1. **Prévisions calculées par LedgerFlow** (`forecast.py`) : trois modèles testés en backtest sur 12 mois,
   le meilleur (plus faible MAPE) est retenu et projeté à 6 mois avec intervalle à 95 %.
   Résultat sur la base simulée : Holt-Winters, MAPE 4,75 % (CA) et 3,87 % (dépenses), contre 8,95 % et
   4,62 % pour la référence saisonnière naïve.
2. **Prévision native SAC** : ajouter une prévision à un graphique de série temporelle, ou créer un scénario
   prédictif de série temporelle (Smart Predict) sur la série mensuelle du CA.

Protocole de comparaison : laisser de côté les 12 derniers mois, laisser SAC prévoir ces 12 mois, puis
calculer le MAPE contre le réel et le comparer à celui de `forecast_report.md`. La méthode automatique de
SAC pour les graphiques est, à ma connaissance, de la famille du lissage exponentiel triple (proche de
Holt-Winters) ; à vérifier dans le tenant utilisé avant de l'écrire dans un rapport.
