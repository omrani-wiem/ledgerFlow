"""Comparaison des performances de requêtes : ancien système (legacy) vs Data Warehouse.

Les deux requêtes de chaque paire répondent à la même question métier. Côté legacy, il faut
normaliser des dates en texte au format mixte et nettoyer les codes à la volée ; côté DWH, on
s'appuie sur la dimension de temps, les clés entières et les index.
"""

from __future__ import annotations

import statistics
import time
from pathlib import Path

from sqlalchemy.engine import Engine


def _month(col: str) -> str:
    return (f"CASE WHEN {col} LIKE '__/__/____' THEN SUBSTR({col},7,4) || '-' || SUBSTR({col},4,2) "
            f"ELSE SUBSTR({col},1,7) END")


def _year(col: str) -> str:
    return f"CASE WHEN {col} LIKE '__/__/____' THEN SUBSTR({col},7,4) ELSE SUBSTR({col},1,4) END"


QUERIES = {
    "Q1 CA mensuel par catégorie": (
        f"SELECT {_month('f.fac_date')} AS m, UPPER(TRIM(p.categorie)) AS cat, SUM(f.montant_ht) AS revenue "
        "FROM factures f JOIN produits p ON p.prod_id = f.prod_id GROUP BY 1, 2 ORDER BY 1, 2",
        "SELECT d.year_month, p.category, SUM(f.net_amount) AS revenue FROM fact_sales f "
        "JOIN dim_date d ON d.date_key = f.date_key JOIN dim_product p ON p.product_key = f.product_key "
        "GROUP BY d.year_month, p.category ORDER BY 1, 2"),
    "Q2 Top 10 clients 2025": (
        "SELECT c.cli_id, SUM(f.montant_ht) AS revenue FROM factures f JOIN clients c ON c.cli_id = f.cli_id "
        f"WHERE {_year('f.fac_date')} = '2025' GROUP BY c.cli_id ORDER BY revenue DESC LIMIT 10",
        "SELECT c.client_id, SUM(f.net_amount) AS revenue FROM fact_sales f "
        "JOIN dim_date d ON d.date_key = f.date_key JOIN dim_client c ON c.client_key = f.client_key "
        "WHERE d.year = 2025 GROUP BY c.client_id ORDER BY revenue DESC LIMIT 10"),
    "Q3 CA annuel par catégorie et segment": (
        f"SELECT {_year('f.fac_date')} AS y, UPPER(TRIM(p.categorie)) AS cat, LOWER(TRIM(c.segment)) AS seg, "
        "SUM(f.montant_ht) AS revenue FROM factures f JOIN produits p ON p.prod_id = f.prod_id "
        "JOIN clients c ON c.cli_id = f.cli_id GROUP BY 1, 2, 3 ORDER BY 1, 2, 3",
        "SELECT d.year, p.category, c.segment, SUM(f.net_amount) AS revenue FROM fact_sales f "
        "JOIN dim_date d ON d.date_key = f.date_key JOIN dim_product p ON p.product_key = f.product_key "
        "JOIN dim_client c ON c.client_key = f.client_key GROUP BY d.year, p.category, c.segment ORDER BY 1, 2, 3"),
    "Q4 Dépenses vs budget par département et mois": (
        f"SELECT a.m, a.d, b.bud, a.act FROM (SELECT {_month('dep_date')} AS m, UPPER(TRIM(dept)) AS d, "
        "SUM(montant) AS act FROM depenses GROUP BY 1, 2) a LEFT JOIN (SELECT mois AS m, UPPER(TRIM(dept)) AS d, "
        "SUM(montant_budget) AS bud FROM budgets GROUP BY 1, 2) b ON a.m = b.m AND a.d = b.d ORDER BY 1, 2",
        "SELECT year_month, department_name, SUM(budget) AS bud, SUM(actual) AS act "
        "FROM vw_expense_budget_vs_actual GROUP BY year_month, department_name ORDER BY 1, 2"),
}


def _time(engine: Engine, sql: str, runs: int) -> tuple[float, int]:
    with engine.connect() as conn:
        rows = conn.exec_driver_sql(sql).fetchall()  # warm-up, non chronométré
        timings = []
        for _ in range(runs):
            start = time.perf_counter()
            rows = conn.exec_driver_sql(sql).fetchall()
            timings.append((time.perf_counter() - start) * 1000)
    return statistics.median(timings), len(rows)


def run_benchmark(source: Engine, dwh: Engine, runs: int = 7) -> list[dict]:
    for engine in (source, dwh):  # statistiques à jour des deux côtés : comparaison équitable
        with engine.begin() as conn:
            conn.exec_driver_sql("ANALYZE")
    results = []
    for name, (legacy_sql, dwh_sql) in QUERIES.items():
        legacy_ms, legacy_rows = _time(source, legacy_sql, runs)
        dwh_ms, dwh_rows = _time(dwh, dwh_sql, runs)
        results.append({"query": name, "legacy_ms": legacy_ms, "dwh_ms": dwh_ms,
                        "speedup": legacy_ms / dwh_ms if dwh_ms else float("nan"),
                        "legacy_rows": legacy_rows, "dwh_rows": dwh_rows})
    return results


def write_report(results: list[dict], reports_dir: Path, dialect: str, runs: int) -> None:
    reports_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# Benchmark de requêtes : legacy vs Data Warehouse", "",
             f"Moteur : **{dialect}** — médiane de {runs} exécutions après un passage de chauffe, "
             "statistiques (ANALYZE) mises à jour des deux côtés.", "",
             "| Requête | Legacy (ms) | DWH (ms) | Ratio legacy/DWH (>1 = DWH plus rapide) | Lignes legacy | Lignes DWH |",
             "|---|---:|---:|---:|---:|---:|"]
    for r in results:
        lines.append(f"| {r['query']} | {r['legacy_ms']:.1f} | {r['dwh_ms']:.1f} | "
                     f"x{r['speedup']:.1f} | {r['legacy_rows']} | {r['dwh_rows']} |")
    lines += ["", "> Les nombres de lignes diffèrent parfois : le legacy contient des doublons, des libellés "
                  "mal normalisés et des dates invalides que l'ETL corrige ou rejette. Les temps dépendent "
                  "du volume et du moteur ; relancer avec `LEDGERFLOW_SCALE` plus grand pour un test de charge."]
    (reports_dir / "benchmark.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
