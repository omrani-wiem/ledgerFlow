"""Génère la base « legacy » : un ancien système financier volontairement imparfait.

Défauts injectés (à corriger par l'ETL) : doublons, valeurs manquantes, formats de dates mixtes,
casse/espaces incohérents, clés étrangères orphelines. Les noms de colonnes sont en minuscules
pour rester portables entre SQLite et PostgreSQL.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Settings
from .db import get_engine
from .reference import COUNTRIES, DEPARTMENTS, EXPENSE_CATEGORIES, PRODUCT_CATEGORIES, SEGMENTS

MONTHS = pd.period_range("2022-01", "2025-12", freq="M")
N_CLIENTS = 300
N_SUPPLIERS = 40


def _clients(rng: np.random.Generator) -> pd.DataFrame:
    df = pd.DataFrame({
        "cli_id": [f"C{i:04d}" for i in range(1, N_CLIENTS + 1)],
        "cli_nom": [f"Client {i:04d} SARL" for i in range(1, N_CLIENTS + 1)],
        "pays": rng.choice(COUNTRIES, N_CLIENTS, p=[0.45, 0.25, 0.10, 0.12, 0.08]),
        "segment": rng.choice(SEGMENTS, N_CLIENTS, p=[0.60, 0.25, 0.15]),
    })
    m = rng.random(N_CLIENTS) < 0.10
    df.loc[m, "cli_nom"] = df.loc[m, "cli_nom"].str.upper() + "  "
    m = rng.random(N_CLIENTS) < 0.08
    df.loc[m, "pays"] = df.loc[m, "pays"].str.lower()
    m = rng.random(N_CLIENTS) < 0.08
    df.loc[m, "segment"] = " " + df.loc[m, "segment"].str.lower()
    return df


def _products(rng: np.random.Generator) -> pd.DataFrame:
    rows, pid = [], 0
    for cat, (price, ratio) in PRODUCT_CATEGORIES.items():
        for k in range(10):
            pid += 1
            p = round(float(price * rng.uniform(0.6, 1.6)), 2)
            cost = round(float(p * ratio * rng.uniform(0.9, 1.1)), 2)
            rows.append((f"P{pid:03d}", f"{cat} {k + 1}", cat, cost, p))
    df = pd.DataFrame(rows, columns=["prod_id", "libelle", "categorie", "cout_unit", "prix_unit"])
    m = rng.random(len(df)) < 0.15
    df.loc[m, "categorie"] = df.loc[m, "categorie"].str.lower() + " "
    return df


def _suppliers(rng: np.random.Generator) -> pd.DataFrame:
    return pd.DataFrame({
        "four_id": [f"S{i:03d}" for i in range(1, N_SUPPLIERS + 1)],
        "four_nom": [f"Fournisseur {i:03d}" for i in range(1, N_SUPPLIERS + 1)],
        "pays": rng.choice(COUNTRIES, N_SUPPLIERS),
    })


def _invoices(rng: np.random.Generator, clients, products, scale: float, seed: int):
    base_lines = 900 * scale
    frames = []
    for t, per in enumerate(MONTHS):
        season = 1 + 0.20 * np.sin(2 * np.pi * (per.month - 3) / 12) + (0.15 if per.month in (11, 12) else 0.0)
        n = max(int(rng.poisson(base_lines * (1 + 0.012 * t) * season)), 1)
        days = rng.integers(1, per.days_in_month + 1, n)
        dates = per.start_time + pd.to_timedelta(days - 1, unit="D")
        prod_idx = rng.integers(0, len(products), n)
        qty = rng.integers(1, 21, n)
        price = products["prix_unit"].to_numpy()[prod_idx] * rng.normal(1, 0.05, n).clip(0.7, 1.3)
        pu = np.round(price, 2)
        remise = rng.choice([0, 0, 0, 5, 10, 15], n)
        frames.append(pd.DataFrame({
            "fac_date": dates,
            "cli_id": clients["cli_id"].to_numpy()[rng.integers(0, len(clients), n)],
            "prod_id": products["prod_id"].to_numpy()[prod_idx],
            "qte": qty,
            "pu": pu,
            "remise_pct": remise,
            "montant_ht": np.round(qty * pu * (1 - remise / 100), 2),
        }))
    f = pd.concat(frames, ignore_index=True).sort_values("fac_date").reset_index(drop=True)
    f.insert(0, "fac_id", [f"F{i:07d}" for i in range(1, len(f) + 1)])

    # budget CA : dérivé du réalisé propre avec un écart aléatoire (plan imparfait)
    monthly = f.groupby(f["fac_date"].dt.to_period("M"))["montant_ht"].sum()
    budget_ca = pd.DataFrame({
        "mois": [str(p) for p in monthly.index],
        "montant_budget": np.round(monthly.to_numpy() * rng.uniform(0.92, 1.06, len(monthly)), 2),
    })

    # formats de dates mixtes
    french = rng.random(len(f)) < 0.30
    f["fac_date"] = np.where(french, f["fac_date"].dt.strftime("%d/%m/%Y"),
                             f["fac_date"].dt.strftime("%Y-%m-%d"))
    n = len(f)
    f.loc[rng.random(n) < 0.010, "cli_id"] = None
    f["qte"] = f["qte"].astype("Int64")
    f.loc[rng.random(n) < 0.008, "qte"] = pd.NA
    f.loc[rng.random(n) < 0.003, "prod_id"] = "P999"          # produit inexistant
    f.loc[rng.random(n) < 0.002, "fac_date"] = "00/00/0000"   # date invalide
    dup = f.sample(frac=0.015, random_state=seed)
    f = pd.concat([f, dup]).sample(frac=1, random_state=seed + 1).reset_index(drop=True)
    return f, budget_ca


def _expenses_and_budgets(rng: np.random.Generator, suppliers: pd.DataFrame, seed: int):
    base = {(d, c): rng.uniform(3000, 12000) * (4 if c == "Personnel" else 1)
            for d, _, _ in DEPARTMENTS for c in EXPENSE_CATEGORIES}
    supplier_ids = suppliers["four_id"].to_numpy()
    exp_rows, bud_rows = [], []
    for t, per in enumerate(MONTHS):
        for dept, _, _ in DEPARTMENTS:
            for cat in EXPENSE_CATEGORIES:
                target = base[(dept, cat)] * (1 + 0.004 * t) * (1 + 0.08 * np.sin(2 * np.pi * per.month / 12))
                actual = target * rng.lognormal(0, 0.12)
                k = int(rng.integers(3, 9))
                parts = rng.dirichlet(np.ones(k)) * actual
                days = rng.integers(1, 29, k)
                for amount, day in zip(parts, days):
                    exp_rows.append((f"{per.year}-{per.month:02d}-{day:02d}", dept,
                                     str(rng.choice(supplier_ids)), cat, round(float(amount), 2)))
                bud_rows.append((str(per), dept, cat, round(float(target * 1.02), 2)))

    e = pd.DataFrame(exp_rows, columns=["dep_date", "dept", "fourn_id", "categorie", "montant"])
    e = e.sort_values("dep_date").reset_index(drop=True)
    e.insert(0, "dep_id", [f"D{i:06d}" for i in range(1, len(e) + 1)])
    n = len(e)
    french = rng.random(n) < 0.30
    iso = pd.to_datetime(e["dep_date"])
    e["dep_date"] = np.where(french, iso.dt.strftime("%d/%m/%Y"), iso.dt.strftime("%Y-%m-%d"))
    m = rng.random(n) < 0.08
    e.loc[m, "dept"] = e.loc[m, "dept"].str.lower()
    m = rng.random(n) < 0.04
    e.loc[m, "dept"] = " " + e.loc[m, "dept"] + " "
    e.loc[rng.random(n) < 0.002, "dept"] = "ZZZ"               # département inconnu
    e.loc[rng.random(n) < 0.05, "categorie"] = e["categorie"].str.lower()
    e.loc[rng.random(n) < 0.02, "fourn_id"] = None
    e.loc[rng.random(n) < 0.003, "montant"] = np.nan
    e = pd.concat([e, e.sample(frac=0.01, random_state=seed)]).sample(frac=1, random_state=seed + 2)
    e = e.reset_index(drop=True)

    b = pd.DataFrame(bud_rows, columns=["mois", "dept", "categorie", "montant_budget"])
    b.insert(0, "bud_id", [f"B{i:06d}" for i in range(1, len(b) + 1)])
    return e, b


def generate_legacy_source(settings: Settings) -> dict[str, int]:
    rng = np.random.default_rng(settings.seed)
    clients, products, suppliers = _clients(rng), _products(rng), _suppliers(rng)
    departements = pd.DataFrame(DEPARTMENTS, columns=["dept_code", "dept_lib", "pole"])
    factures, budget_ca = _invoices(rng, clients, products, settings.scale, settings.seed)
    depenses, budgets = _expenses_and_budgets(rng, suppliers, settings.seed)

    tables = {
        "clients": clients, "produits": products, "fournisseurs": suppliers,
        "departements": departements, "factures": factures, "depenses": depenses,
        "budgets": budgets, "budget_ca": budget_ca,
    }
    engine = get_engine(settings.source_url)
    with engine.begin() as conn:
        for name, df in tables.items():
            df.to_sql(name, conn, if_exists="replace", index=False, chunksize=5000)
    return {name: len(df) for name, df in tables.items()}
