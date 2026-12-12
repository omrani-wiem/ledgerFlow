"""Exporte le modèle en étoile et les vues en CSV (jeux de données importables dans SAP Analytics Cloud).

SAC accepte l'import de fichiers CSV/Excel comme jeux de données : `vw_sac_sales` et `vw_sac_expense`
sont déjà « à plat » (dimensions résolues), `fact_forecast` porte les prévisions et leurs bornes.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sqlalchemy.engine import Engine

EXPORTED = [
    # jeux de données à plat, prêts à importer dans SAC
    "vw_sac_sales", "vw_sac_expense", "vw_monthly_pnl", "vw_revenue_vs_budget",
    "vw_expense_budget_vs_actual", "fact_forecast", "forecast_metrics",
    # modèle en étoile complet (pour reconstruire le modèle dimensionnel)
    "dim_date", "dim_product", "dim_client", "dim_department", "dim_supplier", "dim_expense_category",
    "fact_sales", "fact_expense", "fact_budget_expense", "fact_budget_revenue",
    "etl_rejects",
]


def export_csv(engine: Engine, out_dir: Path) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    with engine.connect() as conn:
        for name in EXPORTED:
            df = pd.read_sql(f"SELECT * FROM {name}", conn)
            df.to_csv(out_dir / f"{name}.csv", index=False, encoding="utf-8")
            counts[name] = len(df)
    return counts
