"""Database health helpers used at startup and by the health endpoint."""

import logging

from sqlalchemy import inspect, text

import app.models  # noqa: F401  (loads every model)
from app.database.base import Base
from app.database.session import engine

logger = logging.getLogger(__name__)


def check_database() -> bool:
    """True if the database answers a simple query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.exception("Database connection failed")
        return False


def missing_tables() -> list[str]:
    """Tables the models expect but the database does not have yet."""
    existing = set(inspect(engine).get_table_names())
    return sorted(set(Base.metadata.tables) - existing)
