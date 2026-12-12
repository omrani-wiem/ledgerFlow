"""Contrôles de qualité et réconciliation source -> Data Warehouse.

Chaque contrôle est indépendant de l'ETL : il interroge la source et le DWH en SQL (ou compare des
ensembles de clés) pour vérifier qu'aucune ligne ni aucun montant n'a été perdu à la migration.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

AMOUNT_TOL = 0.01
MAX_REJECT_RATE = 0.05
MAX_UNKNOWN_CLIENT_RATE = 0.03


@dataclass
class CheckResult:
    name: str
    severity: str  # critical | warning
    passed: bool
    detail: str


def _scalar(engine: Engine, sql: str):
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar()


def _ids(engine: Engine, sql: str) -> set[str]:
    with engine.connect() as conn:
        return {str(r[0]).strip() for r in conn.execute(text(sql))}


def _check(name: str, passed: bool, detail: str, severity: str = "critical") -> CheckResult:
    return CheckResult(name, severity, bool(passed), detail)


FK_CHECKS = [
    ("fact_sales", "date_key", "dim_date"), ("fact_sales", "product_key", "dim_product"),
    ("fact_sales", "client_key", "dim_client"),
    ("fact_expense", "date_key", "dim_date"), ("fact_expense", "department_key", "dim_department"),
    ("fact_expense", "supplier_key", "dim_supplier"), ("fact_expense", "category_key", "dim_expense_category"),
    ("fact_budget_expense", "date_key", "dim_date"),
    ("fact_budget_expense", "department_key", "dim_department"),
    ("fact_budget_expense", "category_key", "dim_expense_category"),
    ("fact_budget_revenue", "date_key", "dim_date"),
]

VALUE_RULES = {
    "sales_quantity_positive": "SELECT COUNT(*) FROM fact_sales WHERE quantity <= 0",
    "sales_amounts_non_negative": "SELECT COUNT(*) FROM fact_sales WHERE net_amount < 0 OR unit_price <= 0",
    "sales_margin_identity": f"SELECT COUNT(*) FROM fact_sales WHERE ABS(net_amount - cogs_amount - margin_amount) > {AMOUNT_TOL}",
    "sales_net_matches_price_x_qty": (
        "SELECT COUNT(*) FROM fact_sales "
        f"WHERE ABS(quantity * unit_price * (1 - discount_pct / 100.0) - net_amount) > {AMOUNT_TOL * 5}"),
    "expense_amount_non_negative": "SELECT COUNT(*) FROM fact_expense WHERE amount < 0",
    "budget_amount_non_negative": "SELECT COUNT(*) FROM fact_budget_expense WHERE budget_amount < 0",
}


def run_quality_checks(source: Engine, dwh: Engine) -> list[CheckResult]:
    r: list[CheckResult] = []

    # 1. unicité des clés métier
    for table, key in [("fact_sales", "invoice_id"), ("fact_expense", "expense_id")]:
        dups = _scalar(dwh, f"SELECT COUNT(*) - COUNT(DISTINCT {key}) FROM {table}")
        r.append(_check(f"unique_{key}", dups == 0, f"{dups} doublon(s) sur {table}.{key}"))

    # 2. intégrité référentielle (une clé NULL est aussi comptée comme orpheline)
    for fact, fk, dim in FK_CHECKS:
        # la clé primaire de la dimension porte le même nom que la clé étrangère du fait
        orphans = _scalar(dwh, f"SELECT COUNT(*) FROM {fact} f LEFT JOIN {dim} d ON d.{fk} = f.{fk} WHERE d.{fk} IS NULL")
        r.append(_check(f"fk_{fact}.{fk}->{dim}", orphans == 0, f"{orphans} ligne(s) orpheline(s)"))

    # 3. règles de valeurs
    for name, sql in VALUE_RULES.items():
        n = _scalar(dwh, sql)
        r.append(_check(name, n == 0, f"{n} ligne(s) en violation"))

    # 4. couverture temporelle : aucun mois manquant dans les ventes
    covered = _scalar(dwh, "SELECT COUNT(DISTINCT d.year_month) FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key")
    expected = _scalar(dwh, "SELECT COUNT(DISTINCT year_month) FROM dim_date WHERE date_key BETWEEN "
                            "(SELECT MIN(date_key) FROM fact_sales) AND (SELECT MAX(date_key) FROM fact_sales)")
    r.append(_check("sales_month_coverage", covered == expected, f"{covered}/{expected} mois couverts"))

    # 5. réconciliation ligne à ligne (ensembles de clés) : tout id source est chargé OU rejeté
    for label, src_sql, key_col, fact, src_table in [
        ("sales", "SELECT DISTINCT fac_id FROM factures", "invoice_id", "fact_sales", "factures"),
        ("expenses", "SELECT DISTINCT dep_id FROM depenses", "expense_id", "fact_expense", "depenses"),
    ]:
        src_ids = _ids(source, src_sql)
        loaded = _ids(dwh, f"SELECT {key_col} FROM {fact}")
        rejected = _ids(dwh, f"SELECT business_key FROM etl_rejects WHERE source_table = '{src_table}'")
        missing, unexpected = src_ids - loaded - rejected, (loaded | rejected) - src_ids
        both = loaded & rejected
        ok = not missing and not unexpected and not both
        r.append(_check(
            f"rowlevel_reconciliation_{label}", ok,
            f"source={len(src_ids)} chargées={len(loaded)} rejetées={len(rejected)} "
            f"perdues={len(missing)} inattendues={len(unexpected)} chargées_et_rejetées={len(both)}"))

    # 6. réconciliation des montants : source (dédoublonnée) = DWH + rejets
    amount_pairs = [
        ("sales", "SELECT SUM(m) FROM (SELECT fac_id, MAX(montant_ht) AS m FROM factures GROUP BY fac_id) t",
         "SELECT COALESCE(SUM(net_amount), 0) FROM fact_sales", "factures"),
        ("expenses", "SELECT SUM(m) FROM (SELECT dep_id, MAX(montant) AS m FROM depenses GROUP BY dep_id) t",
         "SELECT COALESCE(SUM(amount), 0) FROM fact_expense", "depenses"),
        ("budget_expense",
         "SELECT SUM(m) FROM (SELECT dept, mois, categorie, MAX(montant_budget) AS m FROM budgets "
         "GROUP BY dept, mois, categorie) t",
         "SELECT COALESCE(SUM(budget_amount), 0) FROM fact_budget_expense", "budgets"),
        ("budget_revenue", "SELECT SUM(m) FROM (SELECT mois, MAX(montant_budget) AS m FROM budget_ca GROUP BY mois) t",
         "SELECT COALESCE(SUM(budget_amount), 0) FROM fact_budget_revenue", "budget_ca"),
    ]
    for label, src_sql, dwh_sql, src_table in amount_pairs:
        src_total = float(_scalar(source, src_sql) or 0)
        dwh_total = float(_scalar(dwh, dwh_sql) or 0)
        rej_total = float(_scalar(dwh, f"SELECT COALESCE(SUM(source_amount), 0) FROM etl_rejects "
                                       f"WHERE source_table = '{src_table}'") or 0)
        diff = src_total - (dwh_total + rej_total)
        r.append(_check(f"amount_reconciliation_{label}", abs(diff) <= AMOUNT_TOL * 10,
                        f"source={src_total:,.2f} dwh={dwh_total:,.2f} rejets={rej_total:,.2f} écart={diff:,.2f}"))

    # 7. seuils de qualité de la source
    for src_table, id_col, label in [("factures", "fac_id", "sales"), ("depenses", "dep_id", "expenses")]:
        distinct = _scalar(source, f"SELECT COUNT(DISTINCT {id_col}) FROM {src_table}")
        rejected = _scalar(dwh, f"SELECT COUNT(*) FROM etl_rejects WHERE source_table = '{src_table}'")
        rate = rejected / max(distinct, 1)
        r.append(_check(f"reject_rate_{label}", rate <= MAX_REJECT_RATE,
                        f"{rate:.2%} de rejets (seuil {MAX_REJECT_RATE:.0%})"))
    total_sales = _scalar(dwh, "SELECT COUNT(*) FROM fact_sales")
    unknown_clients = _scalar(dwh, "SELECT COUNT(*) FROM fact_sales WHERE client_key = -1")
    rate = unknown_clients / max(total_sales, 1)
    r.append(_check("unknown_client_rate", rate <= MAX_UNKNOWN_CLIENT_RATE,
                    f"{rate:.2%} de ventes sans client (seuil {MAX_UNKNOWN_CLIENT_RATE:.0%})", "warning"))
    return r


def summarize(results: list[CheckResult]) -> dict:
    return {
        "total": len(results),
        "passed": sum(c.passed for c in results),
        "failed_critical": sum((not c.passed) and c.severity == "critical" for c in results),
        "failed_warning": sum((not c.passed) and c.severity == "warning" for c in results),
    }


def write_report(results: list[CheckResult], reports_dir: Path) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "quality_report.json").write_text(
        json.dumps([asdict(c) for c in results], indent=2, ensure_ascii=False), encoding="utf-8")
    s = summarize(results)
    lines = ["# Rapport qualité et réconciliation", "",
             f"**{s['passed']}/{s['total']} contrôles OK** — "
             f"{s['failed_critical']} critique(s) en échec, {s['failed_warning']} avertissement(s).", "",
             "| Contrôle | Sévérité | Résultat | Détail |", "|---|---|---|---|"]
    for c in results:
        lines.append(f"| `{c.name}` | {c.severity} | {'OK' if c.passed else 'ÉCHEC'} | {c.detail} |")
    path = reports_dir / "quality_report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
