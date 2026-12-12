"""Pipeline ETL : extraction de la base legacy, nettoyage, modélisation en étoile, chargement."""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from .reference import COUNTRIES, EXPENSE_CATEGORIES, PRODUCT_CATEGORIES, SEGMENTS, UNKNOWN_KEY
from .warehouse_schema import LOAD_ORDER, create_views, drop_views, metadata

SOURCE_TABLES = ["clients", "produits", "fournisseurs", "departements",
                 "factures", "depenses", "budgets", "budget_ca"]

MONTH_NAMES = ["Janvier", "Fevrier", "Mars", "Avril", "Mai", "Juin", "Juillet", "Aout",
               "Septembre", "Octobre", "Novembre", "Decembre"]


# ------------------------------------------------------------------ utilitaires
def parse_mixed_dates(series: pd.Series) -> pd.Series:
    """Accepte AAAA-MM-JJ et JJ/MM/AAAA ; toute autre valeur devient NaT."""
    s = series.fillna("").astype(str).str.strip()
    iso = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    fr = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(fr)


def standardize(series: pd.Series, canonical: list[str], default: str = "Inconnu") -> pd.Series:
    """Ramène une colonne texte (casse/espaces variables) vers les libellés canoniques."""
    mapping = {c.lower(): c for c in canonical}
    key = series.fillna("").astype(str).str.strip().str.lower()
    return key.map(mapping).fillna(default)


def clean_code(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip().str.upper()


def _with_keys(df: pd.DataFrame, key_name: str) -> pd.DataFrame:
    df = df.reset_index(drop=True)
    df.insert(0, key_name, np.arange(1, len(df) + 1))
    return df


def _stats(read: int, dups: int, rejected: int, loaded: int) -> dict:
    return {"rows_read": int(read), "rows_duplicates": int(dups),
            "rows_rejected": int(rejected), "rows_loaded": int(loaded)}


def _rejects(source_table: str, keys: pd.Series, reasons, amounts: pd.Series) -> pd.DataFrame:
    return pd.DataFrame({
        "source_table": source_table,
        "business_key": keys.to_numpy(),
        "reason": np.asarray(reasons),
        "source_amount": pd.to_numeric(amounts, errors="coerce").to_numpy(),
    })


# ----------------------------------------------------------------- extraction
def extract(engine: Engine) -> dict[str, pd.DataFrame]:
    with engine.connect() as conn:
        return {t: pd.read_sql(text(f"SELECT * FROM {t}"), conn) for t in SOURCE_TABLES}


# ----------------------------------------------------------------- dimensions
def build_dim_date(start: str = "2022-01-01", end: str = "2026-12-31") -> pd.DataFrame:
    d = pd.date_range(start, end, freq="D")
    return pd.DataFrame({
        "date_key": d.strftime("%Y%m%d").astype(int),
        "full_date": d.date,
        "year": d.year,
        "quarter": d.quarter,
        "month": d.month,
        "month_name": [MONTH_NAMES[m - 1] for m in d.month],
        "year_month": d.strftime("%Y-%m"),
        "day": d.day,
        "day_of_week": d.dayofweek + 1,
        "is_month_end": d.is_month_end,
    })


def build_dim_client(raw: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame({
        "client_id": clean_code(raw["cli_id"]),
        "client_name": raw["cli_nom"].astype(str).str.strip().str.replace(r"\s+", " ", regex=True),
        "country": standardize(raw["pays"], COUNTRIES),
        "segment": standardize(raw["segment"], SEGMENTS),
    }).drop_duplicates("client_id").sort_values("client_id")
    unknown = pd.DataFrame([{"client_key": UNKNOWN_KEY, "client_id": "UNKNOWN",
                             "client_name": "Client inconnu", "country": "Inconnu", "segment": "Inconnu"}])
    return pd.concat([unknown, _with_keys(df, "client_key")], ignore_index=True)


def build_dim_product(raw: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame({
        "product_id": clean_code(raw["prod_id"]),
        "product_label": raw["libelle"].astype(str).str.strip(),
        "category": standardize(raw["categorie"], list(PRODUCT_CATEGORIES)),
        "unit_cost": raw["cout_unit"].astype(float),
        "list_price": raw["prix_unit"].astype(float),
    }).drop_duplicates("product_id").sort_values("product_id")
    unknown = pd.DataFrame([{"product_key": UNKNOWN_KEY, "product_id": "UNKNOWN",
                             "product_label": "Produit inconnu", "category": "Inconnu",
                             "unit_cost": 0.0, "list_price": 0.0}])
    return pd.concat([unknown, _with_keys(df, "product_key")], ignore_index=True)


def build_dim_department(raw: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame({
        "department_code": clean_code(raw["dept_code"]),
        "department_name": raw["dept_lib"].astype(str).str.strip(),
        "division": raw["pole"].astype(str).str.strip(),
    }).drop_duplicates("department_code").sort_values("department_code")
    unknown = pd.DataFrame([{"department_key": UNKNOWN_KEY, "department_code": "UNKNOWN",
                             "department_name": "Departement inconnu", "division": "Inconnu"}])
    return pd.concat([unknown, _with_keys(df, "department_key")], ignore_index=True)


def build_dim_supplier(raw: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame({
        "supplier_id": clean_code(raw["four_id"]),
        "supplier_name": raw["four_nom"].astype(str).str.strip(),
        "country": standardize(raw["pays"], COUNTRIES),
    }).drop_duplicates("supplier_id").sort_values("supplier_id")
    unknown = pd.DataFrame([{"supplier_key": UNKNOWN_KEY, "supplier_id": "UNKNOWN",
                             "supplier_name": "Fournisseur inconnu", "country": "Inconnu"}])
    return pd.concat([unknown, _with_keys(df, "supplier_key")], ignore_index=True)


def build_dim_expense_category() -> pd.DataFrame:
    df = pd.DataFrame({"category_name": sorted(EXPENSE_CATEGORIES)})
    unknown = pd.DataFrame([{"category_key": UNKNOWN_KEY, "category_name": "Inconnu"}])
    return pd.concat([unknown, _with_keys(df, "category_key")], ignore_index=True)


# ---------------------------------------------------------------------- faits
def transform_sales(raw: pd.DataFrame, dim_product: pd.DataFrame, dim_client: pd.DataFrame):
    read = len(raw)
    df = raw.copy()
    df["fac_id"] = df["fac_id"].astype(str).str.strip()
    dup = df.duplicated("fac_id", keep="first")
    df = df[~dup].copy()

    df["date"] = parse_mixed_dates(df["fac_date"])
    df["qte"] = pd.to_numeric(df["qte"], errors="coerce")
    df["prod_id"] = clean_code(df["prod_id"])
    df["cli_id"] = clean_code(df["cli_id"])

    prod_key = dict(zip(dim_product["product_id"], dim_product["product_key"]))
    prod_cost = dict(zip(dim_product["product_key"], dim_product["unit_cost"]))
    cli_key = dict(zip(dim_client["client_id"], dim_client["client_key"]))

    reasons = np.select(
        [df["date"].isna().to_numpy(), df["qte"].isna().to_numpy(), (~df["prod_id"].isin(list(prod_key))).to_numpy()],
        ["invalid_date", "missing_quantity", "unknown_product"], default="")
    bad = reasons != ""
    rejects = _rejects("factures", df.loc[bad, "fac_id"], reasons[bad], df.loc[bad, "montant_ht"])

    good = df[~bad]
    sales = pd.DataFrame({
        "invoice_id": good["fac_id"].to_numpy(),
        "date_key": good["date"].dt.strftime("%Y%m%d").astype(int).to_numpy(),
        "product_key": good["prod_id"].map(prod_key).astype(int).to_numpy(),
        "client_key": good["cli_id"].map(cli_key).fillna(UNKNOWN_KEY).astype(int).to_numpy(),
        "quantity": good["qte"].astype(int).to_numpy(),
        "unit_price": good["pu"].astype(float).to_numpy(),
        "discount_pct": good["remise_pct"].fillna(0).astype(float).to_numpy(),
        "net_amount": good["montant_ht"].astype(float).to_numpy(),
    })
    sales["gross_amount"] = (sales["quantity"] * sales["unit_price"]).round(2)
    sales["cogs_amount"] = (sales["quantity"] * sales["product_key"].map(prod_cost)).round(2)
    sales["margin_amount"] = (sales["net_amount"] - sales["cogs_amount"]).round(2)
    sales = _with_keys(sales, "sales_key")
    stats = _stats(read, dup.sum(), bad.sum(), len(sales))
    stats["mapped_to_unknown_client"] = int((sales["client_key"] == UNKNOWN_KEY).sum())
    return sales, rejects, stats


def transform_expenses(raw: pd.DataFrame, dim_department: pd.DataFrame,
                       dim_supplier: pd.DataFrame, dim_category: pd.DataFrame):
    read = len(raw)
    df = raw.copy()
    df["dep_id"] = df["dep_id"].astype(str).str.strip()
    dup = df.duplicated("dep_id", keep="first")
    df = df[~dup].copy()

    df["date"] = parse_mixed_dates(df["dep_date"])
    df["dept"] = clean_code(df["dept"])
    df["montant"] = pd.to_numeric(df["montant"], errors="coerce")
    dept_key = dict(zip(dim_department["department_code"], dim_department["department_key"]))
    sup_key = dict(zip(dim_supplier["supplier_id"], dim_supplier["supplier_key"]))
    cat_key = dict(zip(dim_category["category_name"], dim_category["category_key"]))

    reasons = np.select(
        [df["date"].isna().to_numpy(), df["montant"].isna().to_numpy(), (~df["dept"].isin(list(dept_key))).to_numpy()],
        ["invalid_date", "missing_amount", "unknown_department"], default="")
    bad = reasons != ""
    rejects = _rejects("depenses", df.loc[bad, "dep_id"], reasons[bad], df.loc[bad, "montant"])

    good = df[~bad]
    expenses = pd.DataFrame({
        "expense_id": good["dep_id"].to_numpy(),
        "date_key": good["date"].dt.strftime("%Y%m%d").astype(int).to_numpy(),
        "department_key": good["dept"].map(dept_key).astype(int).to_numpy(),
        "supplier_key": clean_code(good["fourn_id"]).map(sup_key).fillna(UNKNOWN_KEY).astype(int).to_numpy(),
        "category_key": standardize(good["categorie"], EXPENSE_CATEGORIES).map(cat_key)
                        .fillna(UNKNOWN_KEY).astype(int).to_numpy(),
        "amount": good["montant"].astype(float).to_numpy(),
    })
    expenses = _with_keys(expenses, "expense_key")
    stats = _stats(read, dup.sum(), bad.sum(), len(expenses))
    stats["mapped_to_unknown_supplier"] = int((expenses["supplier_key"] == UNKNOWN_KEY).sum())
    return expenses, rejects, stats


def transform_budget_expense(raw: pd.DataFrame, dim_department: pd.DataFrame, dim_category: pd.DataFrame):
    read = len(raw)
    df = raw.copy()
    df["dept"] = clean_code(df["dept"])
    df["category"] = standardize(df["categorie"], EXPENSE_CATEGORIES)
    df["date"] = parse_mixed_dates(df["mois"].astype(str).str.strip() + "-01")
    dup = df.duplicated(["dept", "mois", "category"], keep="first")
    df = df[~dup].copy()
    dept_key = dict(zip(dim_department["department_code"], dim_department["department_key"]))
    cat_key = dict(zip(dim_category["category_name"], dim_category["category_key"]))

    reasons = np.select([df["date"].isna().to_numpy(), (~df["dept"].isin(list(dept_key))).to_numpy()],
                        ["invalid_month", "unknown_department"], default="")
    bad = reasons != ""
    rejects = _rejects("budgets", df.loc[bad, "bud_id"], reasons[bad], df.loc[bad, "montant_budget"])
    good = df[~bad]
    out = pd.DataFrame({
        "date_key": good["date"].dt.strftime("%Y%m%d").astype(int).to_numpy(),
        "department_key": good["dept"].map(dept_key).astype(int).to_numpy(),
        "category_key": good["category"].map(cat_key).fillna(UNKNOWN_KEY).astype(int).to_numpy(),
        "budget_amount": good["montant_budget"].astype(float).to_numpy(),
    })
    out = _with_keys(out, "budget_key")
    return out, rejects, _stats(read, dup.sum(), bad.sum(), len(out))


def transform_budget_revenue(raw: pd.DataFrame):
    read = len(raw)
    df = raw.copy()
    df["date"] = parse_mixed_dates(df["mois"].astype(str).str.strip() + "-01")
    dup = df.duplicated("mois", keep="first")
    df = df[~dup]
    bad = df["date"].isna().to_numpy()
    rejects = _rejects("budget_ca", df.loc[bad, "mois"], np.array(["invalid_month"] * bad.sum()),
                       df.loc[bad, "montant_budget"])
    good = df[~bad]
    out = pd.DataFrame({
        "date_key": good["date"].dt.strftime("%Y%m%d").astype(int).to_numpy(),
        "budget_amount": good["montant_budget"].astype(float).to_numpy(),
    })
    out = _with_keys(out, "budget_key")
    return out, rejects, _stats(read, dup.sum(), bad.sum(), len(out))


# --------------------------------------------------------------------- chargement
def load_warehouse(engine: Engine, tables: dict[str, pd.DataFrame]) -> None:
    drop_views(engine)
    metadata.drop_all(engine)
    metadata.create_all(engine)
    with engine.begin() as conn:
        for name in LOAD_ORDER:
            tables[name].to_sql(name, conn, if_exists="append", index=False, chunksize=5000)
    create_views(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("ANALYZE")


def run_etl(source_engine: Engine, dwh_engine: Engine) -> dict:
    started = datetime.now(timezone.utc)
    run_id = started.strftime("%Y%m%dT%H%M%S")
    raw = extract(source_engine)

    dim_client = build_dim_client(raw["clients"])
    dim_product = build_dim_product(raw["produits"])
    dim_department = build_dim_department(raw["departements"])
    dim_supplier = build_dim_supplier(raw["fournisseurs"])
    dim_category = build_dim_expense_category()

    sales, rej_s, st_s = transform_sales(raw["factures"], dim_product, dim_client)
    expenses, rej_e, st_e = transform_expenses(raw["depenses"], dim_department, dim_supplier, dim_category)
    bud_e, rej_be, st_be = transform_budget_expense(raw["budgets"], dim_department, dim_category)
    bud_r, rej_br, st_br = transform_budget_revenue(raw["budget_ca"])

    rejects = pd.concat([rej_s, rej_e, rej_be, rej_br], ignore_index=True)
    rejects.insert(0, "run_id", run_id)
    rejects = _with_keys(rejects, "reject_id")

    stats = {"fact_sales": st_s, "fact_expense": st_e,
             "fact_budget_expense": st_be, "fact_budget_revenue": st_br}
    finished = datetime.now(timezone.utc)
    log = pd.DataFrame([{
        "run_id": run_id, "table_name": name, **{k: v for k, v in s.items() if k.startswith("rows_")},
        "started_at": started.isoformat(timespec="seconds"), "finished_at": finished.isoformat(timespec="seconds"),
    } for name, s in stats.items()])
    log = _with_keys(log, "log_id")

    tables = {
        "dim_date": build_dim_date(), "dim_product": dim_product, "dim_client": dim_client,
        "dim_department": dim_department, "dim_supplier": dim_supplier, "dim_expense_category": dim_category,
        "fact_sales": sales, "fact_expense": expenses, "fact_budget_expense": bud_e,
        "fact_budget_revenue": bud_r, "etl_rejects": rejects, "etl_run_log": log,
    }
    load_warehouse(dwh_engine, tables)
    return {"run_id": run_id, "tables": stats,
            "rejects_by_reason": rejects.groupby(["source_table", "reason"]).size().rename("n").reset_index()
                                        .to_dict("records")}
