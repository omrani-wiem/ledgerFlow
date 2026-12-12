"""Tests de bout en bout sur une petite base générée."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import text

from ledgerflow.db import get_engine
from ledgerflow.pipeline import cmd_benchmark, cmd_export, cmd_forecast, cmd_quality, main


def _q(settings, sql):
    with get_engine(settings.dwh_url).connect() as conn:
        return conn.execute(text(sql)).scalar()


def test_star_schema_loaded_with_unknown_members(env):
    for dim, key in [("dim_client", "client_key"), ("dim_product", "product_key"),
                     ("dim_department", "department_key"), ("dim_supplier", "supplier_key")]:
        assert _q(env, f"SELECT COUNT(*) FROM {dim} WHERE {key} = -1") == 1
    assert _q(env, "SELECT COUNT(*) FROM fact_sales") > 0
    assert _q(env, "SELECT COUNT(*) FROM dim_date") == 1826


def test_run_log_matches_loaded_rows(env):
    logged = _q(env, "SELECT rows_loaded FROM etl_run_log WHERE table_name = 'fact_sales'")
    assert logged == _q(env, "SELECT COUNT(*) FROM fact_sales")


def test_views_are_queryable_and_consistent(env):
    revenue_view = _q(env, "SELECT SUM(revenue) FROM vw_monthly_pnl")
    assert abs(revenue_view - _q(env, "SELECT SUM(net_amount) FROM fact_sales")) < 0.01
    assert _q(env, "SELECT COUNT(*) FROM vw_expense_budget_vs_actual") == 1200
    assert _q(env, "SELECT COUNT(*) FROM vw_revenue_vs_budget") == 48


def test_quality_gate_passes_on_clean_migration(env):
    summary = cmd_quality(env)
    assert summary["failed_critical"] == 0
    assert (env.reports_dir / "quality_report.md").exists()


def test_etl_is_idempotent(fresh_env):
    from ledgerflow.pipeline import cmd_etl
    before = _q(fresh_env, "SELECT COUNT(*) FROM fact_sales")
    cmd_etl(fresh_env)
    assert _q(fresh_env, "SELECT COUNT(*) FROM fact_sales") == before


def test_forecast_selects_one_model_per_series_and_projects_six_months(fresh_env):
    result = cmd_forecast(fresh_env)
    assert set(result["selected"]) == {"revenue", "expenses"}
    assert _q(fresh_env, "SELECT COUNT(*) FROM forecast_metrics WHERE selected") == 2
    assert _q(fresh_env, "SELECT COUNT(*) FROM fact_forecast WHERE kind = 'future'") == 12
    assert _q(fresh_env, "SELECT MIN(year_month) FROM fact_forecast WHERE kind = 'future'") == "2026-01"
    assert _q(fresh_env, "SELECT COUNT(*) FROM fact_forecast WHERE kind='future' AND lower > upper") == 0


def test_benchmark_returns_a_result_for_each_query(env):
    results = cmd_benchmark(env, runs=2)
    assert len(results) == 4
    assert all(r["legacy_ms"] > 0 and r["dwh_ms"] > 0 for r in results)
    assert (env.reports_dir / "benchmark.md").exists()


def test_cli_quality_returns_nonzero_exit_code_when_gate_fails(fresh_env, monkeypatch):
    with get_engine(fresh_env.dwh_url).begin() as conn:
        conn.execute(text("DELETE FROM fact_sales WHERE sales_key = (SELECT MIN(sales_key) FROM fact_sales)"))
    for k, v in {"LEDGERFLOW_SOURCE_URL": fresh_env.source_url, "LEDGERFLOW_DWH_URL": fresh_env.dwh_url,
                 "LEDGERFLOW_REPORTS_DIR": str(fresh_env.reports_dir)}.items():
        monkeypatch.setenv(k, v)
    assert main(["quality"]) == 1


def test_sac_flat_views_match_the_star_schema(env):
    assert _q(env, "SELECT COUNT(*) FROM vw_sac_sales") == _q(env, "SELECT COUNT(*) FROM fact_sales")
    assert _q(env, "SELECT COUNT(*) FROM vw_sac_expense") == _q(env, "SELECT COUNT(*) FROM fact_expense")
    assert abs(_q(env, "SELECT SUM(margin_amount) FROM vw_sac_sales")
               - _q(env, "SELECT SUM(margin_amount) FROM fact_sales")) < 0.01


def test_export_writes_sac_csv_files(env):
    counts = cmd_export(env)
    assert counts["vw_sac_sales"] == _q(env, "SELECT COUNT(*) FROM fact_sales")
    sales = pd.read_csv(env.exports_dir / "sac" / "vw_sac_sales.csv")
    assert {"invoice_id", "year_month", "product_category", "client_country", "net_amount", "margin_amount"} <= set(sales.columns)
    pnl = pd.read_csv(env.exports_dir / "sac" / "vw_monthly_pnl.csv")
    assert {"year_month", "revenue", "margin_pct", "operating_result"} <= set(pnl.columns)
