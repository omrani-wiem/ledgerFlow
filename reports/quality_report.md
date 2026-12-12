# Rapport qualité et réconciliation

**29/29 contrôles OK** — 0 critique(s) en échec, 0 avertissement(s).

| Contrôle | Sévérité | Résultat | Détail |
|---|---|---|---|
| `unique_invoice_id` | critical | OK | 0 doublon(s) sur fact_sales.invoice_id |
| `unique_expense_id` | critical | OK | 0 doublon(s) sur fact_expense.expense_id |
| `fk_fact_sales.date_key->dim_date` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_sales.product_key->dim_product` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_sales.client_key->dim_client` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_expense.date_key->dim_date` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_expense.department_key->dim_department` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_expense.supplier_key->dim_supplier` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_expense.category_key->dim_expense_category` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_budget_expense.date_key->dim_date` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_budget_expense.department_key->dim_department` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_budget_expense.category_key->dim_expense_category` | critical | OK | 0 ligne(s) orpheline(s) |
| `fk_fact_budget_revenue.date_key->dim_date` | critical | OK | 0 ligne(s) orpheline(s) |
| `sales_quantity_positive` | critical | OK | 0 ligne(s) en violation |
| `sales_amounts_non_negative` | critical | OK | 0 ligne(s) en violation |
| `sales_margin_identity` | critical | OK | 0 ligne(s) en violation |
| `sales_net_matches_price_x_qty` | critical | OK | 0 ligne(s) en violation |
| `expense_amount_non_negative` | critical | OK | 0 ligne(s) en violation |
| `budget_amount_non_negative` | critical | OK | 0 ligne(s) en violation |
| `sales_month_coverage` | critical | OK | 48/48 mois couverts |
| `rowlevel_reconciliation_sales` | critical | OK | source=56605 chargées=55878 rejetées=727 perdues=0 inattendues=0 chargées_et_rejetées=0 |
| `rowlevel_reconciliation_expenses` | critical | OK | source=6468 chargées=6430 rejetées=38 perdues=0 inattendues=0 chargées_et_rejetées=0 |
| `amount_reconciliation_sales` | critical | OK | source=283,879,782.55 dwh=280,321,988.23 rejets=3,557,794.32 écart=0.00 |
| `amount_reconciliation_expenses` | critical | OK | source=13,621,437.74 dwh=13,590,219.29 rejets=31,218.45 écart=-0.00 |
| `amount_reconciliation_budget_expense` | critical | OK | source=13,868,517.84 dwh=13,868,517.84 rejets=0.00 écart=-0.00 |
| `amount_reconciliation_budget_revenue` | critical | OK | source=281,203,751.71 dwh=281,203,751.71 rejets=0.00 écart=-0.00 |
| `reject_rate_sales` | critical | OK | 1.28% de rejets (seuil 5%) |
| `reject_rate_expenses` | critical | OK | 0.59% de rejets (seuil 5%) |
| `unknown_client_rate` | warning | OK | 0.97% de ventes sans client (seuil 3%) |
