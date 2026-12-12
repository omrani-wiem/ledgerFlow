"""Validation du modèle sémantique (concepts SAP Datasphere) contre le schéma réel du Data Warehouse."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from sqlalchemy import Float, Integer, MetaData, Numeric

from .config import ROOT
from .warehouse_schema import metadata as dwh_metadata

MODEL_PATH = ROOT / "datasphere" / "model.yaml"
AGGREGATIONS = {"SUM", "AVG", "MIN", "MAX", "COUNT"}
VARIABLE_KINDS = {"single_value", "multiple_values", "range"}


def load_model(path: Path = MODEL_PATH) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _columns(metadata: MetaData, table: str) -> dict:
    return {c.name: c for c in metadata.tables[table].columns} if table in metadata.tables else {}


def validate_model(model: dict, metadata: MetaData = dwh_metadata) -> list[str]:
    """Renvoie la liste des anomalies (vide = modèle cohérent avec le schéma)."""
    errors: list[str] = []
    dims, facts = model.get("dimensions", {}), model.get("facts", {})

    for name, dim in dims.items():
        cols = _columns(metadata, name)
        if not cols:
            errors.append(f"dimension {name} : table absente du schéma")
            continue
        pk = [c.name for c in metadata.tables[name].primary_key.columns]
        if pk != [dim["key"]]:
            errors.append(f"dimension {name} : clé déclarée {dim['key']} != clé primaire {pk}")
        for attr in dim.get("attributes", []):
            if attr not in cols:
                errors.append(f"dimension {name} : attribut inconnu {attr}")
        for h in dim.get("hierarchies", []):
            for level in h["levels"]:
                if level not in cols:
                    errors.append(f"dimension {name}, hiérarchie {h['name']} : niveau inconnu {level}")

    for name, fact in facts.items():
        cols = _columns(metadata, name)
        if not cols:
            errors.append(f"fait {name} : table absente du schéma")
            continue
        declared = set()
        for a in fact.get("associations", []):
            if a["dimension"] not in dims:
                errors.append(f"fait {name} : association vers une dimension non déclarée {a['dimension']}")
                continue
            col = a["column"]
            if col not in cols:
                errors.append(f"fait {name} : colonne d'association inconnue {col}")
            elif col != dims[a["dimension"]]["key"]:
                errors.append(f"fait {name} : {col} ne correspond pas à la clé de {a['dimension']}")
            else:
                declared.add((col, a["dimension"]))
        # complétude : chaque clé étrangère physique doit avoir son association sémantique
        for fk in metadata.tables[name].foreign_keys:
            if (fk.parent.name, fk.column.table.name) not in declared:
                errors.append(f"fait {name} : clé étrangère {fk.parent.name}->{fk.column.table.name} sans association")
        for mname, m in fact.get("measures", {}).items():
            col = cols.get(m["column"])
            if col is None:
                errors.append(f"fait {name}, mesure {mname} : colonne inconnue {m['column']}")
            elif not isinstance(col.type, (Integer, Float, Numeric)):
                errors.append(f"fait {name}, mesure {mname} : colonne non numérique {m['column']}")
            if m.get("aggregation") not in AGGREGATIONS:
                errors.append(f"fait {name}, mesure {mname} : agrégation invalide {m.get('aggregation')}")

    for name, am in model.get("analytic_models", {}).items():
        fact = facts.get(am["fact"])
        if fact is None:
            errors.append(f"modèle analytique {name} : fait inconnu {am['fact']}")
            continue
        reachable = {a["dimension"] for a in fact["associations"]}
        for d in am["dimensions"]:
            if d not in reachable:
                errors.append(f"modèle analytique {name} : dimension {d} non associée au fait {am['fact']}")
        measures = set(fact["measures"])
        for cname, c in am.get("calculated_measures", {}).items():
            unknown = set(re.findall(r"[a-z_]+", c["formula"])) - measures
            if unknown:
                errors.append(f"modèle analytique {name}, mesure calculée {cname} : mesures inconnues {sorted(unknown)}")
        for v in am.get("variables", []):
            dim, _, attr = v["attribute"].partition(".")
            if dim not in am["dimensions"] or attr not in dims.get(dim, {}).get("attributes", []):
                errors.append(f"modèle analytique {name}, variable {v['name']} : attribut inconnu {v['attribute']}")
            if v["kind"] not in VARIABLE_KINDS:
                errors.append(f"modèle analytique {name}, variable {v['name']} : type invalide {v['kind']}")
    return errors


def summary(model: dict) -> dict:
    return {
        "space": model["space"],
        "dimensions": len(model["dimensions"]),
        "hierarchies": sum(len(d.get("hierarchies", [])) for d in model["dimensions"].values()),
        "facts": len(model["facts"]),
        "measures": sum(len(f["measures"]) for f in model["facts"].values()),
        "analytic_models": len(model["analytic_models"]),
        "calculated_measures": sum(len(a.get("calculated_measures", {})) for a in model["analytic_models"].values()),
    }
