"""Les contrôles qualité doivent détecter une migration défectueuse (sinon ils ne servent à rien)."""

from __future__ import annotations

from sqlalchemy import text

from ledgerflow.db import get_engine
from ledgerflow.quality import run_quality_checks


def _failed(settings) -> set[str]:
    results = run_quality_checks(get_engine(settings.source_url), get_engine(settings.dwh_url))
    return {c.name for c in results if not c.passed}


def _exec(settings, sql):
    with get_engine(settings.dwh_url).begin() as conn:
        conn.execute(text(sql))


def test_clean_migration_has_no_failures(fresh_env):
    assert _failed(fresh_env) == set()


def test_detects_lost_row(fresh_env):
    _exec(fresh_env, "DELETE FROM fact_sales WHERE sales_key = (SELECT MIN(sales_key) FROM fact_sales)")
    failed = _failed(fresh_env)
    assert "rowlevel_reconciliation_sales" in failed
    assert "amount_reconciliation_sales" in failed


def test_detects_altered_amount(fresh_env):
    _exec(fresh_env, "UPDATE fact_expense SET amount = amount + 500 WHERE expense_key = 1")
    assert "amount_reconciliation_expenses" in _failed(fresh_env)


def test_detects_orphan_foreign_key(fresh_env):
    _exec(fresh_env, "UPDATE fact_sales SET product_key = 99999 WHERE sales_key = 1")
    assert "fk_fact_sales.product_key->dim_product" in _failed(fresh_env)


def test_detects_broken_margin_identity(fresh_env):
    _exec(fresh_env, "UPDATE fact_sales SET margin_amount = margin_amount + 10 WHERE sales_key = 1")
    assert "sales_margin_identity" in _failed(fresh_env)


def test_detects_missing_month(fresh_env):
    _exec(fresh_env, "DELETE FROM fact_sales WHERE date_key BETWEEN 20230601 AND 20230630")
    assert "sales_month_coverage" in _failed(fresh_env)
