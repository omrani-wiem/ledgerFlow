# Benchmark de requêtes : legacy vs Data Warehouse

Moteur : **sqlite** — médiane de 7 exécutions après un passage de chauffe, statistiques (ANALYZE) mises à jour des deux côtés.

| Requête | Legacy (ms) | DWH (ms) | Ratio legacy/DWH (>1 = DWH plus rapide) | Lignes legacy | Lignes DWH |
|---|---:|---:|---:|---:|---:|
| Q1 CA mensuel par catégorie | 53.4 | 65.5 | x0.8 | 196 | 192 |
| Q2 Top 10 clients 2025 | 14.7 | 18.0 | x0.8 | 10 | 10 |
| Q3 CA annuel par catégorie et segment | 117.7 | 87.7 | x1.3 | 60 | 64 |
| Q4 Dépenses vs budget par département et mois | 4.7 | 6.0 | x0.8 | 254 | 240 |

> Les nombres de lignes diffèrent parfois : le legacy contient des doublons, des libellés mal normalisés et des dates invalides que l'ETL corrige ou rejette. Les temps dépendent du volume et du moteur ; relancer avec `LEDGERFLOW_SCALE` plus grand pour un test de charge.
