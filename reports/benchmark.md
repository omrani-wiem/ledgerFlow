# Benchmark de requêtes : legacy vs Data Warehouse

Moteur : **postgresql** — médiane de 7 exécutions après un passage de chauffe, statistiques (ANALYZE) mises à jour des deux côtés.

| Requête | Legacy (ms) | DWH (ms) | Ratio legacy/DWH (>1 = DWH plus rapide) | Lignes legacy | Lignes DWH |
|---|---:|---:|---:|---:|---:|
| Q1 CA mensuel par catégorie | 44.3 | 26.2 | x1.7 | 196 | 192 |
| Q2 Top 10 clients 2025 | 26.6 | 10.6 | x2.5 | 10 | 10 |
| Q3 CA annuel par catégorie et segment | 125.2 | 30.7 | x4.1 | 60 | 64 |
| Q4 Dépenses vs budget par département et mois | 6.4 | 5.7 | x1.1 | 254 | 240 |

> Les nombres de lignes diffèrent parfois : le legacy contient des doublons, des libellés mal normalisés et des dates invalides que l'ETL corrige ou rejette. Les temps dépendent du volume et du moteur ; relancer avec `LEDGERFLOW_SCALE` plus grand pour un test de charge.
