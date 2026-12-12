from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine


def get_engine(url: str) -> Engine:
    return create_engine(url)
