import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str = "SanMitra AgentCloud API"
    environment: str = "production"
    database_url: str | None = None


def get_settings() -> Settings:
    return Settings(
        environment=os.getenv("AGENTCLOUD_ENV", "production"),
        database_url=os.getenv("DATABASE_URL"),
    )
