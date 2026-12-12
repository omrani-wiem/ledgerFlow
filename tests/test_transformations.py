"""Tests unitaires des règles de nettoyage (sans base de données)."""

from __future__ import annotations

import pandas as pd

from ledgerflow.etl import (
    build_dim_client,
    build_dim_product,
    parse_mixed_dates,
    standardize,
    transform_sales,
)
from ledgerflow.reference import COUNTRIES, UNKNOWN_KEY


def test_parse_mixed_dates_handles_both_formats_and_invalid():
    s = pd.Series(["2024-03-15", "15/03/2024", " 2024-03-15 ", "00/00/0000", None, "n/a"])
    out = parse_mixed_dates(s)
    assert out.iloc[0] == out.iloc[1] == out.iloc[2] == pd.Timestamp("2024-03-15")
    assert out.iloc[3:].isna().all()


def test_standardize_maps_case_and_whitespace_to_canonical_labels():
    out = standardize(pd.Series([" tunisie", "FRANCE", "Maroc ", "Atlantide", None]), COUNTRIES)
    assert list(out) == ["Tunisie", "France", "Maroc", "Inconnu", "Inconnu"]


def _dims():
    products = build_dim_product(pd.DataFrame({
        "prod_id": ["P001", "P002"], "libelle": ["A", "B"], "categorie": ["logiciels ", "Materiel"],
        "cout_unit": [10.0, 20.0], "prix_unit": [30.0, 40.0]}))
    clients = build_dim_client(pd.DataFrame({
        "cli_id": ["C1", "C2"], "cli_nom": ["Un", "Deux"], "pays": ["tunisie", "France"],
        "segment": [" pme", "Public"]}))
    return products, clients


def _sales_raw():
    return pd.DataFrame({
        "fac_id": ["F1", "F1", "F2", "F3", "F4", "F5", "F6"],
        "fac_date": ["2024-01-10", "2024-01-10", "15/01/2024", "2024-01-20", "00/00/0000", "2024-02-01", "2024-02-02"],
        "cli_id": ["C1", "C1", "C2", None, "C1", "C1", "C2"],
        "prod_id": ["P001", "P001", "P002", "P001", "P001", "P999", "P002"],
        "qte": [2, 2, 1, None, 1, 1, 3],
        "pu": [30.0, 30.0, 40.0, 30.0, 30.0, 30.0, 40.0],
        "remise_pct": [0, 0, 10, 0, 0, 0, 0],
        "montant_ht": [60.0, 60.0, 36.0, 30.0, 30.0, 30.0, 120.0],
    })


def test_sales_deduplicates_rejects_and_keeps_money_accounted_for():
    products, clients = _dims()
    sales, rejects, stats = transform_sales(_sales_raw(), products, clients)

    assert stats["rows_read"] == 7 and stats["rows_duplicates"] == 1
    assert sorted(sales["invoice_id"]) == ["F1", "F2", "F6"]
    reasons = dict(zip(rejects["business_key"], rejects["reason"]))
    assert reasons == {"F3": "missing_quantity", "F4": "invalid_date", "F5": "unknown_product"}
    # aucun euro perdu : chargé + rejeté = montant source dédoublonné
    assert sales["net_amount"].sum() + rejects["source_amount"].sum() == 60 + 36 + 30 + 30 + 30 + 120


def test_sales_margin_and_unknown_client_mapping():
    products, clients = _dims()
    sales, _, _ = transform_sales(_sales_raw(), products, clients)
    f1 = sales[sales["invoice_id"] == "F1"].iloc[0]
    assert f1["gross_amount"] == 60.0 and f1["cogs_amount"] == 20.0 and f1["margin_amount"] == 40.0
    # F2 : remise 10 % -> net 36, coût 20
    f2 = sales[sales["invoice_id"] == "F2"].iloc[0]
    assert f2["net_amount"] == 36.0 and f2["margin_amount"] == 16.0

    raw = _sales_raw()
    raw.loc[raw["fac_id"] == "F6", "cli_id"] = None
    sales2, _, stats2 = transform_sales(raw, *_dims())
    assert stats2["mapped_to_unknown_client"] == 1
    assert sales2.loc[sales2["invoice_id"] == "F6", "client_key"].iloc[0] == UNKNOWN_KEY
