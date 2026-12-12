from __future__ import annotations

import pytest

from ledgerflow.config import Settings
from ledgerflow.pipeline import cmd_etl, cmd_generate


def build_env(base_dir, scale: float = 0.03) -> Settings:
    settings = Settings(
        source_url=f"sqlite:///{(base_dir / 'legacy.db').as_posix()}",
        dwh_url=f"sqlite:///{(base_dir / 'dwh.db').as_posix()}",
        reports_dir=base_dir / "reports",
        exports_dir=base_dir / "exports",
        seed=7,
        scale=scale,
    )
    cmd_generate(settings)
    cmd_etl(settings)
    return settings


@pytest.fixture(scope="session")
def env(tmp_path_factory) -> Settings:
    """Environnement en lecture seule, construit une seule fois."""
    return build_env(tmp_path_factory.mktemp("shared"))


@pytest.fixture()
def fresh_env(tmp_path) -> Settings:
    """Environnement jetable, pour les tests qui corrompent volontairement le DWH."""
    return build_env(tmp_path, scale=0.02)
