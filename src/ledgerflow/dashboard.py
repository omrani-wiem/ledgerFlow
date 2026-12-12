"""Dashboard financier statique (HTML + SVG, sans dépendance) généré depuis le Data Warehouse.

C'est la maquette fonctionnelle de la story SAP Analytics Cloud décrite dans docs/sac_stories.md :
mêmes pages, mêmes mesures, mêmes données. Il ne remplace pas SAC ; il prouve que le modèle
sémantique alimente bien les indicateurs attendus et sert de référence pour recetter la story.
"""

from __future__ import annotations

import html
import json
import math
from datetime import date
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

W, H = 760, 300
PAD_L, PAD_T, PAD_R, PAD_B = 58, 14, 14, 34

CSS = """
:root{--bg:#f7f8fa;--card:#fff;--fg:#1f2430;--muted:#667085;--line:#e4e7ec;--a:#2563eb;--b:#d97706;
--m:#0f766e;--pos:#2563eb;--neg:#d97706;--band:rgba(217,119,6,.15)}
@media (prefers-color-scheme:dark){:root{--bg:#12151c;--card:#1b2029;--fg:#e8eaf0;--muted:#9aa3b2;
--line:#2c3340;--a:#6ea0ff;--b:#f5a524;--m:#2dd4bf;--pos:#6ea0ff;--neg:#f5a524;--band:rgba(245,165,36,.18)}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header,main{max-width:980px;margin:0 auto;padding:0 16px}
header{padding-top:24px}h1{font-size:22px;margin:0 0 4px}.sub{color:var(--muted);margin:0 0 12px}
nav{position:sticky;top:0;background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line);
display:flex;gap:6px;flex-wrap:wrap;z-index:2}
nav a{color:var(--fg);text-decoration:none;padding:4px 10px;border:1px solid var(--line);border-radius:6px;
font-size:13px;background:var(--card)}
section{margin:28px 0}h2{font-size:18px;margin:0 0 12px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:16px 0}
.card,.panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card .l{color:var(--muted);font-size:12px}.card .v{font-size:22px;font-weight:650;margin:2px 0}
.card .d{font-size:12px;color:var(--muted)}
.grid2{display:grid;grid-template-columns:1fr;gap:12px}
.panel h3{font-size:14px;margin:0 0 6px}.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;
color:var(--muted);margin-bottom:4px}.legend i{display:inline-block;width:18px;height:0;border-top:3px solid;
vertical-align:middle;margin-right:5px}.legend i.dash{border-top-style:dashed}
.panel{overflow-x:auto}svg{width:100%;min-width:560px;height:auto;display:block}svg text{fill:var(--muted);font-size:11px}
.grid{stroke:var(--line)}.axis{stroke:var(--muted)}.l-a{stroke:var(--a)}.l-b{stroke:var(--b)}.l-m{stroke:var(--m)}
.f-a{fill:var(--a)}.f-b{fill:var(--b)}.f-m{fill:var(--m)}.f-pos{fill:var(--pos)}.f-neg{fill:var(--neg)}.band{fill:var(--band)}
.s-b{stroke:var(--b);fill:none}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:6px 8px;border-bottom:1px solid var(--line);
text-align:right}th:first-child,td:first-child{text-align:left}th{color:var(--muted);font-weight:600}
.note{color:var(--muted);font-size:12px;margin-top:8px}footer{color:var(--muted);font-size:12px;padding:8px 16px 32px;
max-width:980px;margin:0 auto}
"""


# ----------------------------------------------------------------------- formats
def fr(value: float, digits: int = 1) -> str:
    return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")


def money(value: float) -> str:
    a = abs(value)
    if a >= 1e6:
        return f"{fr(value / 1e6)} M"
    if a >= 1e3:
        return f"{fr(value / 1e3, 0)} k"
    return fr(value, 0)


def pct(value: float | None, digits: int = 1, signed: bool = False) -> str:
    if value is None or pd.isna(value):
        return "n/d"
    s = f"{value * 100:+.{digits}f}" if signed else f"{value * 100:.{digits}f}"
    return s.replace(".", ",") + " %"


def _nice_max(v: float) -> float:
    if v <= 0:
        return 1.0
    exp = 10 ** math.floor(math.log10(v))
    for n in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if v / exp <= n:
            return n * exp
    return 10 * exp


# ------------------------------------------------------------------------ graphiques
def _axes(labels: list[str], ymax: float, ymin: float = 0.0, fmt=money) -> str:
    inner_h = H - PAD_T - PAD_B
    parts = []
    for k in range(5):
        v = ymin + (ymax - ymin) * k / 4
        y = PAD_T + inner_h * (1 - k / 4)
        parts.append(f'<line class="grid" x1="{PAD_L}" x2="{W - PAD_R}" y1="{y:.1f}" y2="{y:.1f}"/>'
                     f'<text x="{PAD_L - 6}" y="{y + 4:.1f}" text-anchor="end">{fmt(v)}</text>')
    n = len(labels)
    step = max(1, math.ceil(n / 8))
    inner_w = W - PAD_L - PAD_R
    for i in range(0, n, step):
        x = PAD_L + (inner_w * i / (n - 1) if n > 1 else 0)
        parts.append(f'<text x="{x:.1f}" y="{H - 12}" text-anchor="middle">{html.escape(labels[i])}</text>')
    return "".join(parts)


def line_svg(labels: list[str], series: list[dict], band: tuple[list, list] | None = None) -> str:
    """series : [{name, values (None = trou), cls ('l-a'...), dash (bool)}]"""
    vals = [v for s in series for v in s["values"] if v is not None]
    if band:
        vals += [v for v in band[1] if v is not None]
    ymax = _nice_max(max(vals))
    n = len(labels)
    inner_w, inner_h = W - PAD_L - PAD_R, H - PAD_T - PAD_B

    def x(i): return PAD_L + (inner_w * i / (n - 1) if n > 1 else 0)
    def y(v): return PAD_T + inner_h * (1 - v / ymax)

    out = [f'<svg viewBox="0 0 {W} {H}" role="img">', _axes(labels, ymax)]
    if band:
        idx = [i for i in range(n) if band[0][i] is not None and band[1][i] is not None]
        if idx:
            up = " ".join(f"{x(i):.1f},{y(band[1][i]):.1f}" for i in idx)
            lo = " ".join(f"{x(i):.1f},{y(band[0][i]):.1f}" for i in reversed(idx))
            out.append(f'<polygon class="band" points="{up} {lo}"/>')
    for s in series:
        path, pen = [], False
        for i, v in enumerate(s["values"]):
            if v is None:
                pen = False
                continue
            path.append(f'{"L" if pen else "M"}{x(i):.1f},{y(v):.1f}')
            pen = True
        dash = ' stroke-dasharray="6 4"' if s.get("dash") else ""
        out.append(f'<path class="{s["cls"]}" d="{" ".join(path)}" fill="none" stroke-width="2.2"{dash}/>')
        for i, v in enumerate(s["values"]):
            if v is not None:
                out.append(f'<circle class="{s["cls"].replace("l-", "f-")}" cx="{x(i):.1f}" cy="{y(v):.1f}" r="2.6">'
                           f'<title>{html.escape(s["name"])} {html.escape(labels[i])} : {money(v)}</title></circle>')
    out.append("</svg>")
    return "".join(out)


def variance_bars_svg(labels: list[str], values: list[float]) -> str:
    """Barres divergentes (écart en %, au-dessus/au-dessous du budget)."""
    bound = _nice_max(max(abs(v) for v in values) * 100) / 100
    n = len(values)
    inner_w, inner_h = W - PAD_L - PAD_R, H - PAD_T - PAD_B

    def y(v): return PAD_T + inner_h * (1 - (v + bound) / (2 * bound))

    out = [f'<svg viewBox="0 0 {W} {H}" role="img">',
           _axes(labels, bound, -bound, fmt=lambda v: pct(v, 0, signed=True))]
    bw = inner_w / n * 0.7
    for i, v in enumerate(values):
        cx = PAD_L + inner_w * (i + 0.5) / n
        top, bottom = (y(v), y(0)) if v >= 0 else (y(0), y(v))
        cls = "f-pos" if v >= 0 else "f-neg"
        out.append(f'<rect class="{cls}" x="{cx - bw / 2:.1f}" y="{top:.1f}" width="{bw:.1f}" '
                   f'height="{max(bottom - top, 1):.1f}"><title>{html.escape(labels[i])} : {pct(v, 1, True)}</title></rect>')
    out.append(f'<line class="axis" x1="{PAD_L}" x2="{W - PAD_R}" y1="{y(0):.1f}" y2="{y(0):.1f}"/></svg>')
    return "".join(out)


def hbars_svg(rows: list[tuple[str, float, float]]) -> str:
    """Barres horizontales : budget (contour) vs réalisé (plein) par libellé."""
    label_w, row_h = 150, 34
    height = row_h * len(rows) + 10
    vmax = max(max(b, a) for _, b, a in rows) * 1.25
    avail = W - label_w - 120
    out = [f'<svg viewBox="0 0 {W} {height}" role="img">']
    for i, (name, budget, actual) in enumerate(rows):
        y0 = 5 + i * row_h
        out.append(f'<text x="{label_w - 8}" y="{y0 + 19}" text-anchor="end">{html.escape(name)}</text>')
        out.append(f'<rect class="f-a" x="{label_w}" y="{y0 + 4}" width="{avail * actual / vmax:.1f}" height="12">'
                   f'<title>Réalisé {html.escape(name)} : {money(actual)}</title></rect>')
        out.append(f'<rect class="s-b" x="{label_w}" y="{y0 + 18}" width="{avail * budget / vmax:.1f}" height="9" '
                   f'stroke-width="1.5"><title>Budget {html.escape(name)} : {money(budget)}</title></rect>')
        var = (actual - budget) / budget if budget else None
        out.append(f'<text x="{label_w + avail * max(actual, budget) / vmax + 8:.1f}" y="{y0 + 18}">'
                   f'{money(actual)} ({pct(var, 1, True)})</text>')
    out.append("</svg>")
    return "".join(out)


def legend(items: list[tuple[str, str, bool]]) -> str:
    return '<div class="legend">' + "".join(
        f'<span><i class="{"dash" if d else ""}" style="border-color:var(--{c})"></i>{html.escape(t)}</span>'
        for t, c, d in items) + "</div>"


def table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


# --------------------------------------------------------------------------- données
def _read(engine: Engine, sql: str) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn)


def _kpi_cards(pnl: pd.DataFrame, rvb: pd.DataFrame) -> tuple[str, int]:
    complete = pnl.groupby("year").size()
    year = int(complete[complete == 12].index.max())
    cur, prev = pnl[pnl.year == year], pnl[pnl.year == year - 1]
    rev, exp = cur.revenue.sum(), cur.expenses.sum()
    growth = rev / prev.revenue.sum() - 1 if len(prev) else None
    margin_pct = cur.margin.sum() / rev
    r = rvb[rvb.year == year]
    vs_budget = r.actual_revenue.sum() / r.budget_revenue.sum() - 1
    cards = [
        ("Chiffre d'affaires", money(rev), f"{pct(growth, 1, True)} vs {year - 1}"),
        ("Taux de marge", pct(margin_pct), f"marge {money(cur.margin.sum())}"),
        ("Dépenses", money(exp), f"{pct(exp / rev)} du CA"),
        ("Résultat opérationnel", money(cur.operating_result.sum()), "marge - dépenses"),
        ("CA vs budget", pct(vs_budget, 1, True), f"budget {money(r.budget_revenue.sum())}"),
    ]
    html_cards = "".join(f'<div class="card"><div class="l">{html.escape(a)}</div>'
                         f'<div class="v">{html.escape(b)}</div><div class="d">{html.escape(c)}</div></div>'
                         for a, b, c in cards)
    return f'<div class="cards">{html_cards}</div>', year


def _forecast_chart(pnl: pd.DataFrame, fc: pd.DataFrame, series: str, column: str, title: str) -> str:
    sel = fc[(fc.series == series)]
    model = sel[sel.kind == "future"].model.iloc[0]
    hist = pnl[["year_month", column]].tail(24).reset_index(drop=True)
    back = sel[(sel.kind == "backtest") & (sel.model == model)].set_index("year_month")
    fut = sel[(sel.kind == "future") & (sel.model == model)].set_index("year_month")
    labels = list(hist.year_month) + list(fut.index)
    actual = list(hist[column]) + [None] * len(fut)
    forecast = [back.forecast.get(m) if m in back.index else (fut.forecast.get(m) if m in fut.index else None)
                for m in labels]
    lower = [fut.lower.get(m) if m in fut.index else None for m in labels]
    upper = [fut.upper.get(m) if m in fut.index else None for m in labels]
    chart = line_svg(labels, [
        {"name": "Réel", "values": actual, "cls": "l-a"},
        {"name": "Prévision", "values": forecast, "cls": "l-b", "dash": True},
    ], band=(lower, upper))
    return (f'<div class="panel"><h3>{html.escape(title)} — modèle {html.escape(model)}</h3>'
            + legend([("Réel", "a", False), ("Prévision (backtest sur 12 mois, puis 6 mois à venir)", "b", True)])
            + chart + '<div class="note">Zone ombrée : intervalle de prévision à 95 %.</div></div>')


def build_dashboard(engine: Engine, reports_dir: Path, out_path: Path) -> Path:
    pnl = _read(engine, "SELECT * FROM vw_monthly_pnl ORDER BY year_month")
    rvb = _read(engine, "SELECT * FROM vw_revenue_vs_budget ORDER BY year_month")
    ebv = _read(engine, "SELECT * FROM vw_expense_budget_vs_actual")
    fc = _read(engine, "SELECT * FROM fact_forecast")
    fm = _read(engine, "SELECT * FROM forecast_metrics")
    log = _read(engine, "SELECT table_name, rows_read, rows_duplicates, rows_rejected, rows_loaded FROM etl_run_log")
    rej = _read(engine, "SELECT source_table, reason, COUNT(*) AS n, COALESCE(SUM(source_amount),0) AS amount "
                        "FROM etl_rejects GROUP BY source_table, reason ORDER BY n DESC")

    cards, year = _kpi_cards(pnl, rvb)
    months = list(pnl.year_month)

    # --- page 1 : synthèse
    annual = pnl.groupby("year").agg(revenue=("revenue", "sum"), margin=("margin", "sum"),
                                     expenses=("expenses", "sum"), result=("operating_result", "sum")).reset_index()
    annual_rows = [[int(r.year), money(r.revenue), money(r.margin), pct(r.margin / r.revenue),
                    money(r.expenses), money(r.result)] for r in annual.itertuples()]
    p1 = ('<div class="panel"><h3>Chiffre d\'affaires et marge par mois</h3>'
          + legend([("Chiffre d'affaires", "a", False), ("Marge", "m", False)])
          + line_svg(months, [{"name": "CA", "values": list(pnl.revenue), "cls": "l-a"},
                              {"name": "Marge", "values": list(pnl.margin), "cls": "l-m"}]) + "</div>"
          '<div class="panel" style="margin-top:12px"><h3>Évolution annuelle</h3>'
          + table(["Année", "CA", "Marge", "Taux de marge", "Dépenses", "Résultat"], annual_rows) + "</div>")

    # --- page 2 : réalisé vs budget
    var = [None if pd.isna(v) else float(v) for v in rvb.variance_pct]
    dept = (ebv[ebv.year == year].groupby("department_name")[["budget", "actual"]].sum().reset_index())
    dept_rows = [[r.department_name, money(r.budget), money(r.actual), money(r.actual - r.budget),
                  pct((r.actual - r.budget) / r.budget, 1, True)] for r in dept.itertuples()]
    p2 = ('<div class="grid2"><div class="panel"><h3>CA réalisé vs budget</h3>'
          + legend([("Réalisé", "a", False), ("Budget", "b", True)])
          + line_svg(list(rvb.year_month), [{"name": "Réalisé", "values": list(rvb.actual_revenue), "cls": "l-a"},
                                            {"name": "Budget", "values": list(rvb.budget_revenue), "cls": "l-b",
                                             "dash": True}]) + "</div>"
          '<div class="panel"><h3>Écart au budget par mois (CA)</h3>'
          + legend([("Au-dessus du budget", "pos", False), ("Sous le budget", "neg", False)])
          + variance_bars_svg(list(rvb.year_month), [v or 0.0 for v in var]) + "</div></div>"
          f'<div class="panel" style="margin-top:12px"><h3>Dépenses vs budget par département, {year}</h3>'
          + table(["Département", "Budget", "Réalisé", "Écart", "Écart %"], dept_rows) + "</div>")

    # --- page 3 : dépenses
    rows3 = [(r.department_name, float(r.budget), float(r.actual)) for r in dept.itertuples()]
    cat = ebv[ebv.year == year].groupby("category_name")[["budget", "actual"]].sum().reset_index()
    cat_rows = [[r.category_name, money(r.budget), money(r.actual), pct((r.actual - r.budget) / r.budget, 1, True)]
                for r in cat.itertuples()]
    p3 = (f'<div class="panel"><h3>Dépenses par département, {year}</h3>'
          + legend([("Réalisé", "a", False), ("Budget", "b", False)]) + hbars_svg(rows3) + "</div>"
          '<div class="panel" style="margin-top:12px"><h3>Par catégorie de dépense</h3>'
          + table(["Catégorie", "Budget", "Réalisé", "Écart %"], cat_rows) + "</div>")

    # --- page 4 : prévisions
    metric_rows = [[r.series, r.model, money(r.mae), money(r.rmse), pct(r.mape / 100, 2), "oui" if r.selected else ""]
                   for r in fm.itertuples()]
    p4 = ('<div class="grid2">'
          + _forecast_chart(pnl, fc, "revenue", "revenue", "Chiffre d'affaires")
          + _forecast_chart(pnl, fc, "expenses", "expenses", "Dépenses") + "</div>"
          '<div class="panel" style="margin-top:12px"><h3>Précision des modèles (backtest sur '
          f'{int(fm.holdout_months.iloc[0])} mois)</h3>'
          + table(["Série", "Modèle", "MAE", "RMSE", "MAPE", "Retenu"], metric_rows) + "</div>")

    # --- page 5 : qualité de la migration
    quality = ""
    qpath = reports_dir / "quality_report.json"
    if qpath.exists():
        checks = json.loads(qpath.read_text(encoding="utf-8"))
        ok = sum(c["passed"] for c in checks)
        quality = f'<p><strong>{ok}/{len(checks)}</strong> contrôles de réconciliation et de qualité réussis.</p>'
    p5 = (quality + '<div class="grid2"><div class="panel"><h3>Journal ETL</h3>'
          + table(["Table", "Lues", "Doublons", "Rejetées", "Chargées"],
                  [[r.table_name, r.rows_read, r.rows_duplicates, r.rows_rejected, r.rows_loaded]
                   for r in log.itertuples()]) + "</div>"
          '<div class="panel"><h3>Lignes rejetées par motif</h3>'
          + table(["Source", "Motif", "Lignes", "Montant"],
                  [[r.source_table, r.reason, r.n, money(r.amount)] for r in rej.itertuples()]) + "</div></div>")

    sections = [("synthese", "1. Synthèse", p1), ("budget", "2. Réalisé vs budget", p2),
                ("depenses", "3. Dépenses", p3), ("previsions", "4. Prévisions", p4),
                ("qualite", "5. Qualité de la migration", p5)]
    nav = "".join(f'<a href="#{i}">{html.escape(t)}</a>' for i, t, _ in sections)
    body = "".join(f'<section id="{i}"><h2>{html.escape(t)}</h2>{c}</section>' for i, t, c in sections)
    doc = (f'<!doctype html><html lang="fr"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1">'
           f'<title>LedgerFlow : reporting financier</title><style>{CSS}</style></head><body>'
           f'<header><h1>Reporting financier : maquette de story SAC</h1>'
           f'<p class="sub">Données synthétiques · exercice de référence {year} · généré le {date.today():%d/%m/%Y} '
           f'depuis le Data Warehouse LedgerFlow</p>{cards}<nav>{nav}</nav></header><main>{body}</main>'
           f'<footer>Même périmètre que la story SAP Analytics Cloud décrite dans docs/sac_stories.md. '
           f'Prévisions : modèles statistiques classiques (Holt-Winters, Ridge), équivalent fonctionnel d\'une '
           f'prévision de série temporelle SAC.</footer></body></html>')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path
