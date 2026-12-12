"""Configuration centralisée, pilotée par variables d'environnement."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = ROOT / "sql"


@dataclass(frozen=True)
class Settings:
    source_url: str
    dwh_url: str
    reports_dir: Path
    exports_dir: Path
    seed: int = 42
    scale: float = 1.0


def get_settings(**overrides) -> Settings:
    data_dir = Path(os.getenv("LEDGERFLOW_DATA_DIR", ROOT / "data"))
    data_dir.mkdir(parents=True, exist_ok=True)
    values = {
        "source_url": os.getenv("LEDGERFLOW_SOURCE_URL", f"sqlite:///{(data_dir / 'legacy.db').as_posix()}"),
        "dwh_url": os.getenv("LEDGERFLOW_DWH_URL", f"sqlite:///{(data_dir / 'dwh.db').as_posix()}"),
        "reports_dir": Path(os.getenv("LEDGERFLOW_REPORTS_DIR", ROOT / "reports")),
        "exports_dir": Path(os.getenv("LEDGERFLOW_EXPORTS_DIR", ROOT / "exports")),
        "seed": int(os.getenv("LEDGERFLOW_SEED", "42")),
        "scale": float(os.getenv("LEDGERFLOW_SCALE", "1.0")),
    }
    values.update(overrides)
    return Settings(**values)
