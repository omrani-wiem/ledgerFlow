-- Compte de résultat mensuel : CA, coût des ventes, marge, dépenses, résultat opérationnel
CREATE VIEW vw_monthly_pnl AS
SELECT
    s.year_month,
    s.year,
    s.revenue,
    s.cogs,
    s.margin,
    CASE WHEN s.revenue = 0 THEN NULL ELSE s.margin * 1.0 / s.revenue END AS margin_pct,
    COALESCE(e.expenses, 0) AS expenses,
    s.margin - COALESCE(e.expenses, 0) AS operating_result
FROM (
    SELECT d.year_month, d.year,
           SUM(f.net_amount)    AS revenue,
           SUM(f.cogs_amount)   AS cogs,
           SUM(f.margin_amount) AS margin
    FROM fact_sales f
    JOIN dim_date d ON d.date_key = f.date_key
    GROUP BY d.year_month, d.year
) s
LEFT JOIN (
    SELECT d.year_month, SUM(x.amount) AS expenses
    FROM fact_expense x
    JOIN dim_date d ON d.date_key = x.date_key
    GROUP BY d.year_month
) e ON e.year_month = s.year_month
