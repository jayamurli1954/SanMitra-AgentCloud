from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base for future application-owned models; no tenant schema is assumed yet."""
