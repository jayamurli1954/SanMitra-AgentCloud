from sqlalchemy import create_engine
from sqlalchemy.engine import Engine


def create_database_engine(database_url: str) -> Engine:
    """Build an engine on explicit request; callers own connection lifecycle."""
    return create_engine(database_url, pool_pre_ping=True)
