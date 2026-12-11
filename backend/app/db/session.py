from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url


def validate_database_url(database_url: str | None, *, environment: str) -> str:
    """Normalize and validate DATABASE_URL; SQLite is limited to local/test environments."""
    normalized_url = (database_url or "").strip()
    if not normalized_url:
        raise ValueError("DATABASE_URL must be a non-empty URL")
    url = make_url(normalized_url)
    if url.get_backend_name().lower() == "sqlite" and environment.strip().lower() not in {"development", "test"}:
        raise ValueError("SQLite is only allowed in development or test environments")
    return normalized_url


def create_database_engine(database_url: str, *, environment: str) -> Engine:
    """Build an engine explicitly; SQLite is limited to local/test environments."""
    normalized_url = validate_database_url(database_url, environment=environment)
    return create_engine(normalized_url, pool_pre_ping=True)
