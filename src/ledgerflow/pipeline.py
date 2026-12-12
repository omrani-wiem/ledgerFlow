"""Point d'entrée : chaque étape est une commande indépendante, orchestrable par Airflow ou la CLI.

    python -m ledgerflow generate | etl | model | quality | forecast | benchmark | export | dashboard | run-all

La commande `quality` renvoie un code de sortie non nul si un contrôle critique échoue :
c'est la « porte qualité » qui bloque la suite du pipeline. `model` fait de même pour le modèle
sémantique (style Datasphere) s'il n'est plus synchronisé avec le schéma du Data Warehouse.
"""

from __future__ import annotations

import argparse
import json
import sys

from . import benchmark, dashboard, export, forecast, quality, semantic
from .config import Settings, get_settings
from .db import get_engine
from .etl import run_etl
from .generate_source import generate_legacy_source


class QualityGateError(RuntimeError):
    pass


class ModelError(RuntimeError):
    pass


def cmd_generate(settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    return generate_legacy_source(settings)


def cmd_etl(settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    return run_etl(get_engine(settings.source_url), get_engine(settings.dwh_url))


def cmd_model(settings: Settings | None = None) -> dict:
    """Valide le modèle sémantique (style Datasphere) contre le schéma du Data Warehouse."""
    model = semantic.load_model()
    errors = semantic.validate_model(model)
    if errors:
        raise ModelError(f"{len(errors)} anomalie(s) dans le modèle sémantique : {errors}")
    return semantic.summary(model)


def cmd_quality(settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    results = quality.run_quality_checks(get_engine(settings.source_url), get_engine(settings.dwh_url))
    quality.write_report(results, settings.reports_dir)
    summary = quality.summarize(results)
    if summary["failed_critical"]:
        failed = [c.name for c in results if not c.passed and c.severity == "critical"]
        raise QualityGateError(f"{summary['failed_critical']} contrôle(s) critique(s) en échec : {failed}")
    return summary


def cmd_forecast(settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    result = forecast.run_forecasts(get_engine(settings.dwh_url))
    forecast.write_report(result, settings.reports_dir)
    return {"selected": result["selected"]}


def cmd_benchmark(settings: Settings | None = None, runs: int = 7) -> list[dict]:
    settings = settings or get_settings()
    source, dwh = get_engine(settings.source_url), get_engine(settings.dwh_url)
    results = benchmark.run_benchmark(source, dwh, runs=runs)
    benchmark.write_report(results, settings.reports_dir, dwh.dialect.name, runs)
    return results


def cmd_export(settings: Settings | None = None) -> dict:
    """CSV prêts à importer dans SAP Analytics Cloud (jeux de données à plat + modèle en étoile)."""
    settings = settings or get_settings()
    return export.export_csv(get_engine(settings.dwh_url), settings.exports_dir / "sac")


def cmd_dashboard(settings: Settings | None = None) -> dict:
    """Maquette HTML de la story SAC, générée depuis le Data Warehouse."""
    settings = settings or get_settings()
    path = dashboard.build_dashboard(get_engine(settings.dwh_url), settings.reports_dir,
                                     settings.reports_dir / "finance_dashboard.html")
    return {"dashboard": str(path)}


def cmd_run_all(settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    out = {"generate": cmd_generate(settings), "etl": cmd_etl(settings), "model": cmd_model(settings)}
    out["quality"] = cmd_quality(settings)
    out["forecast"] = cmd_forecast(settings)
    out["benchmark"] = cmd_benchmark(settings)
    out["export"] = cmd_export(settings)
    out["dashboard"] = cmd_dashboard(settings)
    return out


COMMANDS = {"generate": cmd_generate, "etl": cmd_etl, "model": cmd_model, "quality": cmd_quality,
            "forecast": cmd_forecast, "export": cmd_export, "dashboard": cmd_dashboard, "run-all": cmd_run_all}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ledgerflow", description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=[*COMMANDS, "benchmark"])
    parser.add_argument("--scale", type=float, help="multiplicateur de volume des ventes (défaut : 1.0)")
    parser.add_argument("--seed", type=int, help="graine aléatoire du générateur")
    parser.add_argument("--runs", type=int, default=7, help="nombre d'exécutions chronométrées (benchmark)")
    args = parser.parse_args(argv)

    overrides = {k: v for k, v in {"scale": args.scale, "seed": args.seed}.items() if v is not None}
    settings = get_settings(**overrides)
    try:
        if args.command == "benchmark":
            result = cmd_benchmark(settings, runs=args.runs)
        else:
            result = COMMANDS[args.command](settings)
    except QualityGateError as exc:
        print(f"PORTE QUALITÉ ÉCHOUÉE : {exc}", file=sys.stderr)
        return 1
    except ModelError as exc:
        print(f"MODÈLE SÉMANTIQUE INVALIDE : {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return 0
