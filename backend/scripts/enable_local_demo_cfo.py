"""Local dev helper: grant cfo_agent to a local workspace & generate a sample .xlsx workbook.

Strictly restricted to development/test environments. Never modifies reference repos or
production systems.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.template import build_values_only_template  # noqa: E402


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
            f"Refusing to run with AGENTCLOUD_ENV={env_name!r}. Development/test only."
        )

    slug = sys.argv[1] if len(sys.argv) > 1 else "demo-trading"
    mig_url = (os.environ.get("MIGRATION_DATABASE_URL") or "").strip()
    if not mig_url:
        raise SystemExit("MIGRATION_DATABASE_URL not found in backend/.env.")

    engine = create_engine(mig_url, future=True)
    try:
        with Session(engine) as s:
            ws = s.execute(
                text("SELECT id, name FROM public.workspaces WHERE slug = :slug"),
                {"slug": slug},
            ).first()
            if ws is None:
                raise SystemExit(f"Workspace with slug '{slug}' not found.")
            ws_id, ws_name = ws
            agent_id = s.execute(
                text("SELECT id FROM public.agent_catalogue WHERE agent_key = 'cfo_agent'")
            ).scalar()
            if agent_id is None:
                raise SystemExit("agent_catalogue entry 'cfo_agent' not found.")
            s.execute(
                text(
                    """
                    INSERT INTO public.agent_entitlements (
                        workspace_id, agent_id, status, grant_source, valid_from, granted_by_actor
                    ) VALUES (:wid, :aid, 'trial', 'pilot_manual', now() - interval '1 hour', 'local-demo-script')
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"wid": ws_id, "aid": agent_id},
            )
            s.commit()
            print(f"GRANTED cfo_agent (trial) to workspace '{ws_name}' (slug={slug}).")
    finally:
        engine.dispose()

    out_path = BACKEND_DIR / "demo_trading_snapshot.xlsx"
    out_path.write_bytes(build_values_only_template())
    print(f"GENERATED sample workbook -> {out_path}")
    print("Now refresh http://127.0.0.1:5173 and upload that file under 'Upload Workbook'.")


if __name__ == "__main__":
    main()
