"""DAG Airflow : orchestration quotidienne du pipeline LedgerFlow.

    etl -> quality (porte qualité) -> [forecast, benchmark] -> export_sac -> dashboard

Chaque tâche appelle la CLI du projet (`python -m ledgerflow <commande>`) dans un environnement
Python dédié : les dépendances du projet (pandas 2, SQLAlchemy 2...) restent isolées de celles
d'Airflow. La tâche `quality` échoue (code de sortie 1) si un contrôle critique de réconciliation
ne passe pas, ce qui bloque toutes les tâches en aval : aucun rapport n'est produit sur des
données douteuses.

Variables d'environnement utiles : LEDGERFLOW_HOME (racine du projet), LEDGERFLOW_PYTHON
(interpréteur de l'environnement dédié), LEDGERFLOW_SOURCE_URL, LEDGERFLOW_DWH_URL.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

PROJECT = os.getenv("LEDGERFLOW_HOME", "/opt/ledgerflow")
PYTHON = os.getenv("LEDGERFLOW_PYTHON", "python")


def cli(command: str) -> str:
    return f"cd {PROJECT} && PYTHONPATH=src {PYTHON} -m ledgerflow {command}"


default_args = {
    "owner": "data-engineering",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

# Déclenchement manuel : crée la base « legacy » simulée (uniquement pour la démo).
with DAG(
    dag_id="ledgerflow_bootstrap",
    description="Génère la base source legacy simulée",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args=default_args,
    tags=["ledgerflow", "demo"],
) as bootstrap_dag:
    BashOperator(task_id="generate_legacy_source", bash_command=cli("generate"))

with DAG(
    dag_id="ledgerflow_daily",
    description="ETL, contrôles qualité, prévisions, benchmark, export SAC et dashboard",
    schedule="0 6 * * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["ledgerflow", "finance"],
) as daily_dag:
    etl = BashOperator(task_id="etl", bash_command=cli("etl"))
    # un échec de qualité n'est pas transitoire : inutile de réessayer
    quality = BashOperator(task_id="quality_gate", bash_command=cli("quality"), retries=0)
    forecast = BashOperator(task_id="forecast", bash_command=cli("forecast"))
    benchmark = BashOperator(task_id="benchmark", bash_command=cli("benchmark"))
    export = BashOperator(task_id="export_sac", bash_command=cli("export"))
    dashboard = BashOperator(task_id="dashboard", bash_command=cli("dashboard"))

    etl >> quality >> [forecast, benchmark] >> export >> dashboard
