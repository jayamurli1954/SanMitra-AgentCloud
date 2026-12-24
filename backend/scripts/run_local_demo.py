"""One-click local dev launcher for SanMitra / OfficeMitra Virtual CFO UI walkthroughs.

ZERO production or API changes:
- Strictly refuses to run in staging or production.
- Loads backend/.env (key=value lines, without printing secrets).
- Forces AUTH_PROVIDER=local_test and starts uvicorn on 127.0.0.1:8000.
- Mints a short-lived (10-minute) ES256 JWT from the exact live in-memory
  app.state.auth_provider and prints it once in the terminal to paste into
  http://127.0.0.1:5173.
"""

from __future__ import annotations

import os
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _load_dotenv_if_present(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def main() -> None:
    _load_dotenv_if_present(BACKEND_DIR / ".env")

    env_name = os.environ.get("AGENTCLOUD_ENV", "development").strip().lower()
    if env_name not in ("development", "test"):
        raise SystemExit(
            f"Refusing to run local demo launcher with AGENTCLOUD_ENV={env_name!r}. "
            "Strictly limited to 'development' or 'test'."
        )

    os.environ["AGENTCLOUD_ENV"] = env_name
    os.environ["AUTH_PROVIDER"] = "local_test"
    os.environ.setdefault("AUTH_ACCESS_TOKEN_MAX_TTL_SECONDS", "28800")

    import uvicorn
    from app.auth.local_test_provider import LocalTestAuthProvider
    from app.main import create_app

    app = create_app()
    orig_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def demo_lifespan(application):
        async with orig_lifespan(application):
            provider = getattr(application.state, "auth_provider", None)
            if not isinstance(provider, LocalTestAuthProvider):
                raise RuntimeError("Expected LocalTestAuthProvider in local demo launcher.")
            token = provider.mint_test_token(
                subject="11111111-1111-1111-1111-111111111111",
                session_id=str(uuid.uuid4()),
                email="founder@local.sanmitra.internal",
                full_name="Local Founder Demo",
                ttl_seconds=28800,
            )
            print("\n" + "=" * 72)
            print("LOCAL DEV SERVER READY -> http://127.0.0.1:8000")
            print("OPEN FRONTEND          -> http://127.0.0.1:5173")
            print("PASTE THIS 8-HOUR LOCAL_TEST BEARER TOKEN:")
            print(token)
            print("=" * 72 + "\n", flush=True)
            yield

    app.router.lifespan_context = demo_lifespan
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
