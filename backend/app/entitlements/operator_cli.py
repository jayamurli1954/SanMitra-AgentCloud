"""Operator-controlled CLI for commercial agent entitlement provisioning (ED-01).

MUST be executed strictly outside the customer-facing FastAPI runtime using the dedicated
least-privilege ENTITLEMENTS_OPS_DATABASE_URL (agentcloud_entitlement_ops role).
Never reads DATABASE_URL (agentcloud_app) or prints credentials.
"""

import argparse
from datetime import datetime
import json
import os
import sys
import uuid

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session


def _build_ops_engine(url: str | None = None) -> Engine:
    resolved = (url or os.environ.get("ENTITLEMENTS_OPS_DATABASE_URL") or "").strip()
    if not resolved:
        raise RuntimeError(
            "ENTITLEMENTS_OPS_DATABASE_URL must be set to the agentcloud_entitlement_ops connection URL."
        )
    return create_engine(resolved, future=True)


def _parse_iso_dt(value: str | None) -> datetime | None:
    if value is None:
        return None
    s = value.strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        raise ValueError("Timestamps must include timezone offset (e.g. 'Z' or '+05:30').")
    return dt


def cmd_list(engine: Engine, *, workspace_id: uuid.UUID) -> list[dict]:
    with Session(engine) as s:
        rows = s.execute(
            text("SELECT * FROM public.ops_list_workspace_entitlements(:wid)"),
            {"wid": workspace_id},
        ).mappings().all()
        s.rollback()
    return [
        {k: (str(v) if isinstance(v, (uuid.UUID, datetime)) else v) for k, v in dict(r).items()}
        for r in rows
    ]


def cmd_grant(
    engine: Engine,
    *,
    workspace_id: uuid.UUID,
    agent_key: str,
    status: str,
    operator: str,
    grant_source: str = "pilot_manual",
    valid_from: datetime | None = None,
    valid_until: datetime | None = None,
    commercial_ref: str | None = None,
    indefinite: bool = False,
) -> uuid.UUID:
    with Session(engine) as s:
        ent_id: uuid.UUID = s.execute(
            text(
                """
                SELECT public.ops_grant_agent_entitlement(
                    :wid, :key, :status, :op, :src, :vf, :vu, :ref, :indef
                )
                """
            ),
            {
                "wid": workspace_id,
                "key": agent_key,
                "status": status,
                "op": operator,
                "src": grant_source,
                "vf": valid_from,
                "vu": valid_until,
                "ref": commercial_ref,
                "indef": indefinite,
            },
        ).scalar_one()
        s.commit()
    return ent_id


def cmd_revoke(
    engine: Engine,
    *,
    workspace_id: uuid.UUID,
    agent_key: str,
    operator: str,
    reason: str | None = None,
) -> uuid.UUID | None:
    with Session(engine) as s:
        ent_id: uuid.UUID | None = s.execute(
            text("SELECT public.ops_revoke_agent_entitlement(:wid, :key, :op, :reason)"),
            {"wid": workspace_id, "key": agent_key, "op": operator, "reason": reason},
        ).scalar_one()
        s.commit()
    return ent_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="operator_cli",
        description="SanMitra AgentCloud operator entitlement provisioning CLI (ED-01).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="Inspect workspace entitlements.")
    p_list.add_argument("--workspace-id", required=True, type=uuid.UUID)

    p_grant = sub.add_parser("grant", help="Grant trial or active entitlement (audited).")
    p_grant.add_argument("--workspace-id", required=True, type=uuid.UUID)
    p_grant.add_argument("--agent-key", required=True)
    p_grant.add_argument("--status", required=True, choices=("trial", "active"))
    p_grant.add_argument("--operator", required=True)
    p_grant.add_argument("--grant-source", default="pilot_manual", choices=("pilot_manual", "dev_seed"))
    p_grant.add_argument("--valid-from", default=None)
    p_grant.add_argument("--valid-until", default=None)
    p_grant.add_argument("--indefinite", action="store_true", default=False)
    p_grant.add_argument("--commercial-ref", default=None)

    p_revoke = sub.add_parser("revoke", help="Revoke active/trial entitlement (audited, idempotent).")
    p_revoke.add_argument("--workspace-id", required=True, type=uuid.UUID)
    p_revoke.add_argument("--agent-key", required=True)
    p_revoke.add_argument("--operator", required=True)
    p_revoke.add_argument("--reason", default=None)

    args = parser.parse_args(argv)
    engine = _build_ops_engine()
    try:
        if args.command == "list":
            print(json.dumps({"items": cmd_list(engine, workspace_id=args.workspace_id)}, indent=2))
        elif args.command == "grant":
            ent_id = cmd_grant(
                engine,
                workspace_id=args.workspace_id,
                agent_key=args.agent_key,
                status=args.status,
                operator=args.operator,
                grant_source=args.grant_source,
                valid_from=_parse_iso_dt(args.valid_from),
                valid_until=_parse_iso_dt(args.valid_until),
                commercial_ref=args.commercial_ref,
                indefinite=args.indefinite,
            )
            print(json.dumps({"entitlement_id": str(ent_id), "status": args.status}))
        elif args.command == "revoke":
            ent_id = cmd_revoke(
                engine,
                workspace_id=args.workspace_id,
                agent_key=args.agent_key,
                operator=args.operator,
                reason=args.reason,
            )
            print(json.dumps({"revoked_entitlement_id": str(ent_id) if ent_id else None}))
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
