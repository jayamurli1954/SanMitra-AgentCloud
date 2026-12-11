from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


def set_transaction_tenant_context(
    session: Session,
    *,
    user_id: UUID | None = None,
    workspace_id: UUID | None = None,
) -> None:
    """Bind transaction-local user and workspace context for PostgreSQL RLS."""
    session.execute(
        text("SELECT pg_catalog.set_config('app.current_user_id', :uid, true)"),
        {"uid": str(user_id) if user_id is not None else ""},
    )
    session.execute(
        text("SELECT pg_catalog.set_config('app.current_workspace_id', :wid, true)"),
        {"wid": str(workspace_id) if workspace_id is not None else ""},
    )
