"""Vérifie le DAG Airflow : syntaxe toujours, structure complète si Airflow est installé."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

DAG_FILE = Path(__file__).resolve().parents[1] / "dags" / "ledgerflow_dag.py"


def test_dag_file_is_valid_python_and_declares_expected_tasks():
    source = DAG_FILE.read_text(encoding="utf-8")
    ast.parse(source)
    for task_id in ["etl", "quality_gate", "forecast", "benchmark", "export_sac", "dashboard"]:
        assert f'task_id="{task_id}"' in source
    assert "etl >> quality >> [forecast, benchmark] >> export >> dashboard" in source


def test_dag_structure_with_airflow():
    pytest.importorskip("airflow")
    from airflow.models import DagBag

    bag = DagBag(dag_folder=str(DAG_FILE.parent), include_examples=False)
    assert not bag.import_errors
    dag = bag.get_dag("ledgerflow_daily")
    assert dag.get_task("quality_gate").downstream_task_ids == {"forecast", "benchmark"}
    assert dag.get_task("export_sac").upstream_task_ids == {"forecast", "benchmark"}
    assert dag.get_task("dashboard").upstream_task_ids == {"export_sac"}
    assert dag.get_task("quality_gate").retries == 0
