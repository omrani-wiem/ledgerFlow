from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ledgerflow.forecast import MODELS, forecast_series, metrics, seasonal_naive


def _series(trend: float = 0.0, n: int = 48) -> pd.Series:
    idx = pd.period_range("2022-01", periods=n, freq="M")
    seasonal = 100 * np.sin(2 * np.pi * np.arange(n) / 12)
    return pd.Series(1000 + trend * np.arange(n) + seasonal, index=idx)


def test_metrics_known_values():
    m = metrics([100, 200], [110, 180])
    assert m["mae"] == pytest.approx(15)
    assert m["rmse"] == pytest.approx(np.sqrt((100 + 400) / 2))
    assert m["mape"] == pytest.approx(10.0)


def test_metrics_ignore_zero_actuals_for_mape():
    assert metrics([0, 100], [10, 90])["mape"] == pytest.approx(10.0)


def test_seasonal_naive_is_exact_on_pure_seasonality():
    s = _series()
    pred = seasonal_naive(s.iloc[:-12], 12)
    assert np.allclose(pred, s.iloc[-12:].to_numpy())


@pytest.mark.parametrize("name", list(MODELS))
def test_every_model_returns_one_value_per_horizon_step(name):
    assert len(MODELS[name](_series(trend=5), 6)) == 6


def test_forecast_series_flags_exactly_one_model_and_builds_intervals():
    rows, metric_rows = forecast_series(_series(trend=5), "revenue", horizon=6, holdout=12)
    assert sum(m["selected"] for m in metric_rows) == 1
    future = [r for r in rows if r["kind"] == "future"]
    assert [r["year_month"] for r in future] == ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
    assert all(r["lower"] <= r["forecast"] <= r["upper"] for r in future)
    assert len([r for r in rows if r["kind"] == "backtest"]) == 12 * len(MODELS)


def test_trend_aware_model_beats_seasonal_naive_on_trending_series():
    _, metric_rows = forecast_series(_series(trend=20), "revenue")
    mape = {m["model"]: m["mape"] for m in metric_rows}
    assert min(mape["holt_winters"], mape["ridge_trend_season"]) < mape["seasonal_naive"]
