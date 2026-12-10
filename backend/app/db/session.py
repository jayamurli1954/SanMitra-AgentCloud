from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url


def create_database_engine(database_url: str, *, environment: str) -> Engine:
    """Build an engine explicitly; SQLite is limited to local/test environments."""
    if not database_url.strip():
        raise ValueError("DATABASE_URL must be a non-empty URL")
    url = make_url(database_url)
    if url.get_backend_name() == "sqlite" and environment.lower() not in {"development", "test"}:
        raise ValueError("SQLite is only allowed in development or test environments")
    return create_engine(database_url, pool_pre_ping=True)
