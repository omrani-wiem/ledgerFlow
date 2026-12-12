"""Le modèle sémantique (style Datasphere) doit rester synchronisé avec le schéma du Data Warehouse."""

from __future__ import annotations

import copy

import pytest

from ledgerflow.pipeline import ModelError, cmd_model
from ledgerflow.semantic import load_model, summary, validate_model


def test_shipped_model_is_consistent_with_schema():
    assert validate_model(load_model()) == []


def test_cmd_model_reports_summary():
    s = cmd_model()
    assert s["dimensions"] == 6 and s["facts"] == 4 and s["analytic_models"] == 4
    assert s["hierarchies"] == 4 and s["calculated_measures"] == 2


def test_every_physical_foreign_key_has_a_semantic_association():
    model = load_model()
    model["facts"]["fact_sales"]["associations"] = [
        a for a in model["facts"]["fact_sales"]["associations"] if a["dimension"] != "dim_client"]
    errors = validate_model(model)
    assert any("client_key->dim_client sans association" in e for e in errors)


@pytest.mark.parametrize("mutate, expected", [
    (lambda m: m["facts"]["fact_sales"]["measures"]["net_revenue"].update(column="nope"), "colonne inconnue nope"),
    (lambda m: m["facts"]["fact_sales"]["measures"]["net_revenue"].update(column="invoice_id"), "non numérique"),
    (lambda m: m["facts"]["fact_sales"]["measures"]["net_revenue"].update(aggregation="MEDIAN"), "agrégation invalide"),
    (lambda m: m["dimensions"]["dim_product"]["hierarchies"][0]["levels"].append("ghost"), "niveau inconnu ghost"),
    (lambda m: m["dimensions"]["dim_client"].update(key="client_id"), "clé déclarée client_id"),
    (lambda m: m["analytic_models"]["FIN_SALES"]["calculated_measures"]["margin_pct"].update(formula="margin / ghost"),
     "mesures inconnues ['ghost']"),
    (lambda m: m["analytic_models"]["FIN_SALES"]["variables"][0].update(attribute="dim_date.ghost"), "attribut inconnu"),
    (lambda m: m["analytic_models"]["FIN_SALES"]["dimensions"].append("dim_department"), "non associée"),
])
def test_validator_detects_broken_models(mutate, expected):
    model = copy.deepcopy(load_model())
    mutate(model)
    assert any(expected in e for e in validate_model(model))


def test_cmd_model_raises_on_invalid_model(monkeypatch):
    broken = load_model()
    broken["facts"]["fact_sales"]["measures"]["net_revenue"]["column"] = "nope"
    monkeypatch.setattr("ledgerflow.semantic.load_model", lambda *a, **k: broken)
    with pytest.raises(ModelError):
        cmd_model()


def test_summary_counts_measures():
    assert summary(load_model())["measures"] == 8
