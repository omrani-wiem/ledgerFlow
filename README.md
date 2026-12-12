# LedgerFlow

Migration d'un reporting financier vers une architecture Data Warehouse moderne, dans l'esprit
**SAP BW → SAP Datasphere + SAP Analytics Cloud** : modèle de données, vues métiers, story de reporting,
prévisions et comparaison de performances. Le pipeline est de plus **orchestré (Apache Airflow),
conteneurisé (Docker), testé (pytest, 47 tests) et validé en CI (GitHub Actions)**, avec une **porte
qualité** qui bloque les rapports si la migration perd ou altère des données.

> Aucun système SAP n'a été utilisé : tout est simulé avec des outils gratuits (SQLite ou PostgreSQL,
> Python, SQL). Le modèle sémantique est exprimé avec les concepts Datasphere et se rejoue dans un tenant
> d'essai ; la story SAC est spécifiée et maquettée. Voir « Limites ».

## Correspondance avec l'offre (stage SAP BW → Datasphere / SAC)

| Mission | Réalisé dans LedgerFlow |
|---|---|
| Analyser le reporting et les besoins métier existants | `docs/migration_analysis.md` : profils, catalogue de 9 indicateurs, correspondance BW → Datasphere |
| Recréer le modèle de données dans Datasphere | `datasphere/model.yaml` : 6 dimensions (4 hiérarchies), 4 faits, 8 mesures, 4 modèles analytiques, variables ; **validé automatiquement** contre le schéma (`python -m ledgerflow model`) |
| Développer les vues métiers et les dashboards SAC | `sql/views/` (vues métiers et vues à plat `vw_sac_*`), exports CSV importables dans SAC, story spécifiée dans `docs/sac_stories.md`, **maquette HTML** `reports/finance_dashboard.html` |
| Mettre en place des prévisions financières | `forecast.py` : 3 modèles, backtest 12 mois, projection 6 mois avec intervalle à 95 % ; protocole de comparaison avec la prévision native SAC |
| Comparer les performances BW / Datasphere | `benchmark.py` : 4 requêtes métier équivalentes, legacy vs DWH (approximation, voir résultats) |
| SQL, data modeling, finance | Modèle en étoile, réconciliation comptable (écart de montants 0,00), écarts budget, marge, résultat |

## Architecture

```
 Legacy (SQLite / PostgreSQL)         Data Warehouse (étoile)             Consommation
┌───────────────────────────┐       ┌──────────────────────────┐       ┌─────────────────────────┐
│ factures, depenses,       │  ETL  │ dim_date, dim_product,   │       │ Vues métiers + à plat   │
│ budgets, budget_ca,       ├──────►│ dim_client, dim_department│──────►│ Export CSV pour SAC     │
│ clients, produits, ...    │ pandas│ dim_supplier, dim_expense │       │ Maquette de story (HTML)│
│ doublons, NULL, dates     │ + SQL │ fact_sales, fact_expense, │       │ Prévisions, benchmark   │
│ mixtes, orphelins         │       │ fact_budget_*, etl_rejects│       └─────────────────────────┘
└───────────────────────────┘       └──────────────────────────┘
   Airflow : etl → quality_gate → [forecast, benchmark] → export_sac → dashboard
```

## Démarrage rapide (Python seulement)

```bash
pip install -r requirements.txt
export PYTHONPATH=src
python -m ledgerflow run-all     # source, ETL, modèle, qualité, prévisions, benchmark, export SAC, dashboard
pytest -q                        # 47 tests
```

Résultats : `reports/` (qualité, prévisions, benchmark, `finance_dashboard.html` à ouvrir dans un navigateur)
et `exports/sac/` (CSV). Commandes individuelles :
`generate | etl | model | quality | forecast | benchmark | export | dashboard | run-all`
(`--scale 5` pour multiplier le volume, `--seed`, `--runs`). Par défaut tout tourne sur SQLite ; pour
PostgreSQL, voir `.env.example`.

### Avec Docker (PostgreSQL + Airflow)

```bash
docker compose up -d postgres
docker compose run --rm pipeline run-all     # pipeline complet sur PostgreSQL
docker compose up -d airflow                 # http://localhost:8080  (admin / admin)
```

Dans Airflow : lancer `ledgerflow_bootstrap` une fois (crée la source simulée), puis `ledgerflow_daily`.

## Ce que fait chaque étape

| Étape | Rôle |
|---|---|
| `generate` | Crée la base legacy : 4 ans de factures (~57 000 lignes), dépenses, budgets mensuels, référentiels. Défauts injectés : doublons, quantités/montants manquants, dates `AAAA-MM-JJ` et `JJ/MM/AAAA` mélangées, casse et espaces incohérents, clés orphelines. |
| `etl` | Extraction, dédoublonnage, normalisation, résolution des clés, calcul du coût des ventes et de la marge. Lignes inexploitables dans `etl_rejects` avec un motif ; clients/fournisseurs inconnus rattachés à un membre `-1`. Idempotent. |
| `model` | Valide `datasphere/model.yaml` contre le schéma : colonnes, clés, hiérarchies, mesures numériques, mesures calculées, variables, et présence d'une association pour **chaque** clé étrangère. |
| `quality` | 29 contrôles indépendants de l'ETL : unicité, intégrité référentielle, règles de valeurs, couverture mensuelle, **réconciliation ligne à ligne** (chaque id source est chargé ou rejeté, jamais perdu) et **réconciliation des montants** (source = DWH + rejets). Code de sortie 1 si un contrôle critique échoue. |
| `forecast` | Backtest sur 12 mois de trois modèles (saisonnier naïf, Holt-Winters, Ridge tendance+saison), sélection par MAPE, projection à 6 mois avec intervalle à 95 %. |
| `benchmark` | 4 requêtes métier équivalentes sur legacy et DWH, médiane de 7 exécutions après chauffe. |
| `export` | 18 CSV dans `exports/sac/` : jeux de données à plat (`vw_sac_sales`, `vw_sac_expense`), vues, prévisions, modèle en étoile. |
| `dashboard` | Génère `reports/finance_dashboard.html` (5 pages, sans dépendance, thème clair/sombre, lisible sur mobile). |

## Résultats sur la base simulée (graine 42)

- **Qualité** : 29/29 contrôles OK. 56 605 factures distinctes : 55 878 chargées, 727 rejetées (1,3 %) ;
  écart de montants après migration : 0,00. Les tests injectent des corruptions (ligne perdue, montant
  modifié, clé orpheline, mois manquant) et vérifient que la porte qualité les détecte.
- **Prévisions** (backtest 12 mois) : Holt-Winters retenu pour les deux séries, MAPE 4,75 % sur le chiffre
  d'affaires et 3,87 % sur les dépenses, contre 8,95 % et 4,62 % pour la référence saisonnière naïve.
- **Benchmark** (résultat nuancé, à présenter tel quel) :
  - SQLite : pas de gain (ratio 0,8 à 1,4), la base est petite et mono-fichier.
  - PostgreSQL 16 (échelle 0,5) : DWH 1,9× à 2,9× plus rapide sur 3 requêtes sur 4, à égalité sur la 4ᵉ.
    Le gain vient surtout de la suppression du nettoyage de dates et de libellés à la volée.

Les données sont **synthétiques** : ces chiffres valident la mécanique du projet, pas une situation réelle.

## Structure

```
src/ledgerflow/   generate_source, etl, semantic, quality, forecast, benchmark, export, dashboard, pipeline (CLI)
datasphere/       model.yaml : modèle sémantique (dimensions, faits, modèles analytiques)
sql/views/        vues métiers et vues à plat pour SAC
dags/             DAG Airflow
docker/           Dockerfiles et init PostgreSQL
docs/             analyse BW → Datasphere, spécification de la story SAC
tests/            47 tests
reports/          derniers rapports générés
```

## Limites

- **Pas de SAP** : ni SAP BW, ni Datasphere, ni SAC n'ont été utilisés. Le « legacy » est une base
  relationnelle simulée, donc le benchmark approxime la comparaison BW / Datasphere sans l'égaler.
  `model.yaml` n'est pas un fichier importable dans Datasphere : c'est la spécification à rejouer à la main.
- Les prévisions natives de SAC n'ont pas été exécutées ; `docs/sac_stories.md` donne le protocole de comparaison.
- Chargement complet (drop/recreate) à chaque exécution ; pas de chargement incrémental ni de SCD type 2.
- Le conteneur Airflow (`docker-compose.yml`) et le job `airflow-dag` de la CI n'ont pas été exécutés ; le DAG
  est validé syntaxiquement et le pipeline complet l'a été sur PostgreSQL 16.


