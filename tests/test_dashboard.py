from __future__ import annotations

import re

from sqlalchemy import text

from ledgerflow.dashboard import _nice_max, fr, line_svg, money, pct, variance_bars_svg
from ledgerflow.db import get_engine
from ledgerflow.pipeline import cmd_dashboard, cmd_forecast, cmd_quality


def test_french_number_formats():
    assert fr(1234567.891, 1) == "1 234 567,9"
    assert money(6_250_000) == "6,2 M" or money(6_250_000) == "6,3 M"
    assert money(12_400) == "12 k" and money(950) == "950"
    assert pct(0.0475, 2) == "4,75 %" and pct(-0.031, 1, signed=True) == "-3,1 %"
    assert pct(None) == "n/d"


def test_nice_max_rounds_up_to_readable_axis_bound():
    assert _nice_max(0.0) == 1.0
    assert _nice_max(87) == 100
    assert _nice_max(6_100_000) == 8_000_000 or _nice_max(6_100_000) >= 6_100_000
    assert all(_nice_max(v) >= v for v in (0.3, 7, 99, 1234, 6_100_000))


def test_line_svg_handles_gaps_and_band():
    svg = line_svg(["2025-01", "2025-02", "2025-03"],
                   [{"name": "A", "values": [10.0, None, 30.0], "cls": "l-a"}],
                   band=([None, None, 20.0], [None, None, 40.0]))
    assert svg.count("<path") == 1 and svg.count("M") >= 2  # deux segments séparés par le trou
    assert "<circle" in svg and svg.count("<circle") == 2
    assert "polygon" in svg


def test_variance_bars_one_rect_per_month():
    svg = variance_bars_svg(["a", "b", "c"], [0.05, -0.02, 0.0])
    assert svg.count("<rect") == 3 and "f-neg" in svg and "f-pos" in svg


def test_dashboard_is_generated_with_all_sections_and_consistent_kpis(fresh_env):
    cmd_forecast(fresh_env)
    cmd_quality(fresh_env)
    out = cmd_dashboard(fresh_env)["dashboard"]
    page = open(out, encoding="utf-8").read()
    for section in ("synthese", "budget", "depenses", "previsions", "qualite"):
        assert f'id="{section}"' in page
    assert "contrôles de réconciliation et de qualité réussis" in page
    assert page.count("<svg") >= 6 and "NaN" not in page and "None" not in page

    # le CA affiché dans la carte KPI correspond au CA du DWH pour l'exercice de référence
    year = int(re.search(r"exercice de référence (\d{4})", page).group(1))
    with get_engine(fresh_env.dwh_url).connect() as conn:
        revenue = conn.execute(text(f"SELECT SUM(revenue) FROM vw_monthly_pnl WHERE year = {year}")).scalar()
    shown = re.search(r"Chiffre d&#x27;affaires</div><div class=\"v\">([^<]+)</div>", page).group(1)
    assert shown == money(revenue)
