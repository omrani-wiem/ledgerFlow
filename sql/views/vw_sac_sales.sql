-- Vue de consommation « à plat » des ventes (équivalent d'une Fact View Datasphere avec ses
-- associations résolues) : importable telle quelle comme jeu de données SAP Analytics Cloud.
CREATE VIEW vw_sac_sales AS
SELECT
    f.invoice_id,
    d.full_date,
    d.year,
    d.quarter,
    d.year_month,
    p.product_id,
    p.product_label,
    p.category AS product_category,
    c.client_id,
    c.client_name,
    c.country AS client_country,
    c.segment AS client_segment,
    f.quantity,
    f.gross_amount,
    f.net_amount,
    f.cogs_amount,
    f.margin_amount
FROM fact_sales f
JOIN dim_date d    ON d.date_key = f.date_key
JOIN dim_product p ON p.product_key = f.product_key
JOIN dim_client c  ON c.client_key = f.client_key
