"""Prévisions du chiffre d'affaires et des dépenses : backtest de 3 modèles, sélection, projection."""

from __future__ import annotations

import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sqlalchemy import text
from sqlalchemy.engine import Engine
from statsmodels.tsa.holtwinters import ExponentialSmoothing

SERIES_SQL = {
    "revenue": "SELECT d.year_month AS ym, SUM(f.net_amount) AS value FROM fact_sales f "
               "JOIN dim_date d ON d.date_key = f.date_key GROUP BY d.year_month ORDER BY d.year_month",
    "expenses": "SELECT d.year_month AS ym, SUM(f.amount) AS value FROM fact_expense f "
                "JOIN dim_date d ON d.date_key = f.date_key GROUP BY d.year_month ORDER BY d.year_month",
}


def load_series(engine: Engine, name: str) -> pd.Series:
    with engine.connect() as conn:
        df = pd.read_sql(text(SERIES_SQL[name]), conn)
    s = pd.Series(df["value"].to_numpy(dtype=float), index=pd.PeriodIndex(df["ym"], freq="M"))
    return s.reindex(pd.period_range(s.index.min(), s.index.max(), freq="M")).interpolate()


# ------------------------------------------------------------------- modèles
def seasonal_naive(train: pd.Series, horizon: int) -> np.ndarray:
    last_year = train.to_numpy()[-12:]
    return np.array([last_year[i % 12] for i in range(horizon)])


def holt_winters(train: pd.Series, horizon: int) -> np.ndarray:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = ExponentialSmoothing(train.to_numpy(), trend="add", seasonal="add", seasonal_periods=12,
                                     initialization_method="estimated").fit()
    return np.asarray(model.forecast(horizon))


def ridge_trend_season(train: pd.Series, horizon: int) -> np.ndarray:
    def features(t: np.ndarray, months: np.ndarray) -> np.ndarray:
        return np.column_stack([t, np.eye(12)[months - 1]])

    n = len(train)
    future = pd.period_range(train.index[-1] + 1, periods=horizon, freq="M")
    model = Ridge(alpha=1.0).fit(features(np.arange(n), train.index.month.to_numpy()), train.to_numpy())
    return model.predict(features(np.arange(n, n + horizon), future.month.to_numpy()))


MODELS: dict[str, Callable[[pd.Series, int], np.ndarray]] = {
    "seasonal_naive": seasonal_naive,
    "holt_winters": holt_winters,
    "ridge_trend_season": ridge_trend_season,
}


def metrics(actual: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    actual, pred = np.asarray(actual, float), np.asarray(pred, float)
    err = actual - pred
    nonzero = actual != 0
    return {
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mape": float(np.mean(np.abs(err[nonzero] / actual[nonzero])) * 100) if nonzero.any() else float("nan"),
    }


# --------------------------------------------------------------- orchestration
def forecast_series(series: pd.Series, name: str, horizon: int = 6, holdout: int = 12):
    train, test = series.iloc[:-holdout], series.iloc[-holdout:]
    backtest_rows, metric_rows, preds = [], [], {}
    for model_name, fn in MODELS.items():
        pred = fn(train, holdout)
        preds[model_name] = pred
        metric_rows.append({"series": name, "model": model_name, **metrics(test.to_numpy(), pred)})
        for period, p, a in zip(test.index, pred, test.to_numpy()):
            backtest_rows.append({"series": name, "model": model_name, "kind": "backtest",
                                  "year_month": str(period), "forecast": float(p), "lower": None,
                                  "upper": None, "actual": float(a)})

    best = min(metric_rows, key=lambda m: m["mape"])["model"]
    for m in metric_rows:
        m["selected"] = m["model"] == best
        m["holdout_months"] = holdout

    sigma = float(np.std(test.to_numpy() - preds[best], ddof=1))
    future_pred = MODELS[best](series, horizon)
    future_index = pd.period_range(series.index[-1] + 1, periods=horizon, freq="M")
    future_rows = [{"series": name, "model": best, "kind": "future", "year_month": str(p),
                    "forecast": float(v), "lower": float(v - 1.96 * sigma), "upper": float(v + 1.96 * sigma),
                    "actual": None} for p, v in zip(future_index, future_pred)]
    return backtest_rows + future_rows, metric_rows


def run_forecasts(engine: Engine, horizon: int = 6, holdout: int = 12) -> dict:
    rows, metric_rows = [], []
    for name in SERIES_SQL:
        r, m = forecast_series(load_series(engine, name), name, horizon, holdout)
        rows += r
        metric_rows += m
    with engine.begin() as conn:
        conn.exec_driver_sql("DELETE FROM fact_forecast")
        conn.exec_driver_sql("DELETE FROM forecast_metrics")
        pd.DataFrame(rows).to_sql("fact_forecast", conn, if_exists="append", index=False)
        pd.DataFrame(metric_rows).to_sql("forecast_metrics", conn, if_exists="append", index=False)
    return {"selected": {m["series"]: m["model"] for m in metric_rows if m["selected"]},
            "metrics": metric_rows, "horizon": horizon, "holdout": holdout}


def write_report(result: dict, reports_dir) -> None:
    reports_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# Rapport de prévisions", "",
             f"Backtest sur les {result['holdout']} derniers mois, projection sur {result['horizon']} mois.", "",
             "| Série | Modèle | MAE | RMSE | MAPE | Retenu |", "|---|---|---:|---:|---:|:-:|"]
    for m in result["metrics"]:
        lines.append(f"| {m['series']} | {m['model']} | {m['mae']:,.0f} | {m['rmse']:,.0f} | "
                     f"{m['mape']:.2f}% | {'✔' if m['selected'] else ''} |")
    (reports_dir / "forecast_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
