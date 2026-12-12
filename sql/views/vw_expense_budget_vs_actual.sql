-- Dépenses réalisées vs budget, par mois, département et catégorie
CREATE VIEW vw_expense_budget_vs_actual AS
SELECT
    d.year_month,
    d.year,
    dep.department_name,
    cat.category_name,
    b.budget_amount AS budget,
    COALESCE(a.actual_amount, 0) AS actual,
    COALESCE(a.actual_amount, 0) - b.budget_amount AS variance,
    CASE WHEN b.budget_amount = 0 THEN NULL
         ELSE (COALESCE(a.actual_amount, 0) - b.budget_amount) * 1.0 / b.budget_amount
    END AS variance_pct
FROM fact_budget_expense b
JOIN dim_date d             ON d.date_key = b.date_key
JOIN dim_department dep     ON dep.department_key = b.department_key
JOIN dim_expense_category cat ON cat.category_key = b.category_key
LEFT JOIN (
    SELECT d2.year_month, x.department_key, x.category_key, SUM(x.amount) AS actual_amount
    FROM fact_expense x
    JOIN dim_date d2 ON d2.date_key = x.date_key
    GROUP BY d2.year_month, x.department_key, x.category_key
) a ON a.year_month = d.year_month
   AND a.department_key = b.department_key
   AND a.category_key = b.category_key
