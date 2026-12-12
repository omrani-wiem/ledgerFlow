-- Chiffre d'affaires réalisé vs budget mensuel
CREATE VIEW vw_revenue_vs_budget AS
SELECT
    d.year_month,
    d.year,
    b.budget_amount AS budget_revenue,
    COALESCE(p.revenue, 0) AS actual_revenue,
    COALESCE(p.revenue, 0) - b.budget_amount AS variance,
    CASE WHEN b.budget_amount = 0 THEN NULL
         ELSE (COALESCE(p.revenue, 0) - b.budget_amount) * 1.0 / b.budget_amount
    END AS variance_pct
FROM fact_budget_revenue b
JOIN dim_date d ON d.date_key = b.date_key
LEFT JOIN vw_monthly_pnl p ON p.year_month = d.year_month
