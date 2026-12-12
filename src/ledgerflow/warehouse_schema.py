"""Schéma en étoile du Data Warehouse (compatible SQLite et PostgreSQL)."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
)
from sqlalchemy.engine import Engine

from .config import SQL_DIR

metadata = MetaData()


def _key(name: str) -> Column:
    return Column(name, Integer, primary_key=True, autoincrement=False)


# ----------------------------------------------------------------- dimensions
dim_date = Table(
    "dim_date", metadata,
    _key("date_key"),
    Column("full_date", Date, nullable=False),
    Column("year", Integer, nullable=False),
    Column("quarter", Integer, nullable=False),
    Column("month", Integer, nullable=False),
    Column("month_name", String(20), nullable=False),
    Column("year_month", String(7), nullable=False),
    Column("day", Integer, nullable=False),
    Column("day_of_week", Integer, nullable=False),
    Column("is_month_end", Boolean, nullable=False),
    Index("ix_dim_date_year_month", "year_month"),
)

dim_product = Table(
    "dim_product", metadata,
    _key("product_key"),
    Column("product_id", String(20), nullable=False, unique=True),
    Column("product_label", String(100), nullable=False),
    Column("category", String(50), nullable=False),
    Column("unit_cost", Float, nullable=False),
    Column("list_price", Float, nullable=False),
)

dim_client = Table(
    "dim_client", metadata,
    _key("client_key"),
    Column("client_id", String(20), nullable=False, unique=True),
    Column("client_name", String(100), nullable=False),
    Column("country", String(50), nullable=False),
    Column("segment", String(50), nullable=False),
)

dim_department = Table(
    "dim_department", metadata,
    _key("department_key"),
    Column("department_code", String(10), nullable=False, unique=True),
    Column("department_name", String(100), nullable=False),
    Column("division", String(50), nullable=False),
)

dim_supplier = Table(
    "dim_supplier", metadata,
    _key("supplier_key"),
    Column("supplier_id", String(20), nullable=False, unique=True),
    Column("supplier_name", String(100), nullable=False),
    Column("country", String(50), nullable=False),
)

dim_expense_category = Table(
    "dim_expense_category", metadata,
    _key("category_key"),
    Column("category_name", String(50), nullable=False, unique=True),
)

# ---------------------------------------------------------------------- faits
fact_sales = Table(
    "fact_sales", metadata,
    _key("sales_key"),
    Column("invoice_id", String(20), nullable=False, unique=True),
    Column("date_key", Integer, ForeignKey("dim_date.date_key"), nullable=False),
    Column("product_key", Integer, ForeignKey("dim_product.product_key"), nullable=False),
    Column("client_key", Integer, ForeignKey("dim_client.client_key"), nullable=False),
    Column("quantity", Integer, nullable=False),
    Column("unit_price", Float, nullable=False),
    Column("discount_pct", Float, nullable=False),
    Column("gross_amount", Float, nullable=False),
    Column("net_amount", Float, nullable=False),
    Column("cogs_amount", Float, nullable=False),
    Column("margin_amount", Float, nullable=False),
    Index("ix_fact_sales_date", "date_key"),
    Index("ix_fact_sales_product", "product_key"),
    Index("ix_fact_sales_client", "client_key"),
)

fact_expense = Table(
    "fact_expense", metadata,
    _key("expense_key"),
    Column("expense_id", String(20), nullable=False, unique=True),
    Column("date_key", Integer, ForeignKey("dim_date.date_key"), nullable=False),
    Column("department_key", Integer, ForeignKey("dim_department.department_key"), nullable=False),
    Column("supplier_key", Integer, ForeignKey("dim_supplier.supplier_key"), nullable=False),
    Column("category_key", Integer, ForeignKey("dim_expense_category.category_key"), nullable=False),
    Column("amount", Float, nullable=False),
    Index("ix_fact_expense_date", "date_key"),
    Index("ix_fact_expense_dept", "department_key"),
)

fact_budget_expense = Table(
    "fact_budget_expense", metadata,
    _key("budget_key"),
    Column("date_key", Integer, ForeignKey("dim_date.date_key"), nullable=False),
    Column("department_key", Integer, ForeignKey("dim_department.department_key"), nullable=False),
    Column("category_key", Integer, ForeignKey("dim_expense_category.category_key"), nullable=False),
    Column("budget_amount", Float, nullable=False),
    UniqueConstraint("date_key", "department_key", "category_key", name="uq_budget_expense_grain"),
)

fact_budget_revenue = Table(
    "fact_budget_revenue", metadata,
    _key("budget_key"),
    Column("date_key", Integer, ForeignKey("dim_date.date_key"), nullable=False, unique=True),
    Column("budget_amount", Float, nullable=False),
)

# --------------------------------------------------- audit ETL et prévisions
etl_rejects = Table(
    "etl_rejects", metadata,
    _key("reject_id"),
    Column("run_id", String(30), nullable=False),
    Column("source_table", String(30), nullable=False),
    Column("business_key", String(40)),
    Column("reason", String(40), nullable=False),
    Column("source_amount", Float),
)

etl_run_log = Table(
    "etl_run_log", metadata,
    _key("log_id"),
    Column("run_id", String(30), nullable=False),
    Column("table_name", String(40), nullable=False),
    Column("rows_read", Integer, nullable=False),
    Column("rows_duplicates", Integer, nullable=False),
    Column("rows_rejected", Integer, nullable=False),
    Column("rows_loaded", Integer, nullable=False),
    Column("started_at", String(32), nullable=False),
    Column("finished_at", String(32), nullable=False),
)

fact_forecast = Table(
    "fact_forecast", metadata,
    Column("series", String(20), primary_key=True),
    Column("model", String(40), primary_key=True),
    Column("kind", String(10), primary_key=True),  # backtest | future
    Column("year_month", String(7), primary_key=True),
    Column("forecast", Float, nullable=False),
    Column("lower", Float),
    Column("upper", Float),
    Column("actual", Float),
)

forecast_metrics = Table(
    "forecast_metrics", metadata,
    Column("series", String(20), primary_key=True),
    Column("model", String(40), primary_key=True),
    Column("mae", Float, nullable=False),
    Column("rmse", Float, nullable=False),
    Column("mape", Float, nullable=False),
    Column("selected", Boolean, nullable=False),
    Column("holdout_months", Integer, nullable=False),
)

# ordre de chargement (dimensions -> faits -> audit)
LOAD_ORDER = [
    "dim_date", "dim_product", "dim_client", "dim_department", "dim_supplier", "dim_expense_category",
    "fact_sales", "fact_expense", "fact_budget_expense", "fact_budget_revenue",
    "etl_rejects", "etl_run_log",
]

# ordre de création des vues (vw_revenue_vs_budget dépend de vw_monthly_pnl)
VIEWS = ["vw_monthly_pnl", "vw_expense_budget_vs_actual", "vw_revenue_vs_budget", "vw_sac_sales", "vw_sac_expense"]


def drop_views(engine: Engine) -> None:
    with engine.begin() as conn:
        for view in reversed(VIEWS):
            conn.exec_driver_sql(f"DROP VIEW IF EXISTS {view}")


def create_views(engine: Engine) -> None:
    with engine.begin() as conn:
        for view in VIEWS:
            conn.exec_driver_sql((SQL_DIR / "views" / f"{view}.sql").read_text(encoding="utf-8"))
