-- Vue de consommation « à plat » des dépenses, importable comme jeu de données SAC
CREATE VIEW vw_sac_expense AS
SELECT
    x.expense_id,
    d.full_date,
    d.year,
    d.quarter,
    d.year_month,
    dep.department_code,
    dep.department_name,
    dep.division,
    cat.category_name AS expense_category,
    s.supplier_name,
    x.amount
FROM fact_expense x
JOIN dim_date d               ON d.date_key = x.date_key
JOIN dim_department dep       ON dep.department_key = x.department_key
JOIN dim_supplier s           ON s.supplier_key = x.supplier_key
JOIN dim_expense_category cat ON cat.category_key = x.category_key
