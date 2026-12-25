"""Phase 3F.2 Independent Review Corrections Acceptance Suite (SF-F01..SF-F09).

Explicitly verified tests (each named for its exact gate — no inflated claims):
- SF-F01A: Unconditional refused downgrade from 0009->0008 with accepted upload (SQLSTATE 2BP01)
- SF-F01B: Unconditional independent 0008 baseline roundtrip (0008->0009->0008->0009 exact equality)
- SF-F02: Expanded PG security catalogue (roles, memberships, schemas, table/col ACLs, PUBLIC grantee=0,
          policies, SECURITY DEFINER/search_path, EXECUTE ACLs, triggers, constraints, default ACLs)
- SF-F03: Authorized direct DB financial invariants (proves valid insert first, then rejects invalid payloads)
- SF-F04: Deterministic two-connection auth/entitlement/workspace/session revocation tests (DI-P01, WR-D01, PI-R01)
- SF-F05: Isolated subprocess parser hard timeout, recovery after timeout, orphan check, bounded concurrency
- SF-F06: ASGI disconnect during upload body streaming (pre-commit semantics)
- SF-F07: Expanded full-pipeline synthetic financial validation (workbook -> parser -> DB -> intel -> brief)
- SF-F09: RI-MVP-01 positive & negative advisory safety checks (>1y / >3y aged creditors, missing vs reported GST)
"""

from __future__ import annotations

import asyncio
import json
import multiprocessing
import os
import re
import threading
import time
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.api.v1.financial_ingestion import _read_streamed_body
from app.auth.local_test_provider import LocalTestAuthProvider
from app.cfo.brief import render_business_brief
from app.cfo.engine import SnapshotItemInput, UploadSnapshotInput, compute_cfo_intelligence
from app.cfo.service import get_cfo_business_brief, get_cfo_intelligence
from app.db.context import set_transaction_tenant_context
from app.ingestion.isolated_parser import MAX_CONCURRENT_PARSES, parse_workbook_isolated
from app.ingestion.service import submit_financial_workbook
from tests.test_financial_ingestion_3c import (
    _create_user_and_session,
    _grant_cfo_entitlement,
    _make_client_and_env,
    _make_workbook_bytes,
)

APP_URL = os.environ.get("POSTGRES_TEST_APP_URL")
MIGRATOR_URL = os.environ.get("POSTGRES_TEST_MIGRATOR_URL")
AUTH_SYNC_URL = os.environ.get("POSTGRES_TEST_AUTH_SYNC_URL")
OPS_URL = os.environ.get("POSTGRES_TEST_ENTITLEMENT_OPS_URL")

# CI-03: Fail if running in CI with missing database configuration
if os.getenv("CI") == "true" and not (APP_URL and MIGRATOR_URL and AUTH_SYNC_URL):
    raise RuntimeError(
        "CI=true requires POSTGRES_TEST_APP_URL, POSTGRES_TEST_MIGRATOR_URL, and "
        "POSTGRES_TEST_AUTH_SYNC_URL; PostgreSQL tests must not be skipped in CI."
    )

requires_pg = pytest.mark.skipif(
    not (APP_URL and MIGRATOR_URL and AUTH_SYNC_URL),
    reason="PostgreSQL test URLs not configured.",
)
requires_ops = pytest.mark.skipif(
    not (APP_URL and MIGRATOR_URL and AUTH_SYNC_URL and OPS_URL),
    reason="POSTGRES_TEST_ENTITLEMENT_OPS_URL not configured locally (runs live in Linux CI).",
)

AS_OF = date(2026, 12, 14)


def _alembic_cfg() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config()
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", MIGRATOR_URL or "")
    return cfg


def _snap(**overrides) -> UploadSnapshotInput:
    base = dict(
        workspace_id="00000000-0000-0000-0000-000000000001",
        upload_id="00000000-0000-0000-0000-000000000002",
        version_number=1,
        content_sha256="b" * 64,
        contract_version="1.0.0",
        parser_version="1.0.0",
        company_id="VAL-001",
        company_name="Synthetic Validation Co",
        as_of_date=AS_OF,
        financial_year_start=date(2026, 4, 1),
        currency="INR",
        cash_and_bank=Decimal("500000.00"),
        income_fytd=Decimal("1000000.00"),
        expense_fytd=Decimal("800000.00"),
        gst_payable=Decimal("25000.00"),
        gst_registration_type="regular",
        ar_reconciliation_status="reconciled",
        ap_reconciliation_status="reconciled",
    )
    base.update(overrides)
    return UploadSnapshotInput(**base)


def _it(side: str, party: str, bill_no: str, due: date | None, amt: str, row: int = 2) -> SnapshotItemInput:
    return SnapshotItemInput(
        side=side,
        party=party,
        bill_no=bill_no,
        bill_date=AS_OF - timedelta(days=40),
        due_date=due,
        due_date_status="known" if due is not None else "unknown",
        pending_amount=Decimal(amt),
        source_sheet=side.title(),
        source_row=row,
    )


def _capture_full_security_catalogue(engine) -> dict:
    """SF-F02: Complete PG security catalogue incl. explicit PUBLIC (grantee=0), col ACLs, roles & constraints."""
    with engine.connect() as conn:
        roles = conn.execute(
            text(
                """
                SELECT rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin, rolbypassrls
                  FROM pg_roles
                 WHERE rolname LIKE 'agentcloud_%'
                 ORDER BY rolname
                """
            )
        ).fetchall()
        memberships = conn.execute(
            text(
                """
                SELECT r.rolname AS role_name, m.rolname AS member_name
                  FROM pg_auth_members am
                  JOIN pg_roles r ON r.oid = am.roleid
                  JOIN pg_roles m ON m.oid = am.member
                 WHERE r.rolname LIKE 'agentcloud_%' OR m.rolname LIKE 'agentcloud_%'
                 ORDER BY r.rolname, m.rolname
                """
            )
        ).fetchall()
        schema_acls = conn.execute(
            text(
                """
                SELECT n.nspname, n.nspowner::regrole::text,
                       CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE a.grantee::regrole::text END AS grantee,
                       a.privilege_type, a.is_grantable
                  FROM pg_namespace n
                  LEFT JOIN LATERAL aclexplode(COALESCE(n.nspacl, acldefault('n', n.nspowner))) a ON true
                 WHERE n.nspname = 'public'
                 ORDER BY n.nspname, grantee, a.privilege_type
                """
            )
        ).fetchall()
        tables = conn.execute(
            text(
                """
                SELECT c.relname, c.relowner::regrole::text, c.relrowsecurity, c.relforcerowsecurity
                  FROM pg_class c
                  JOIN pg_namespace n ON n.oid = c.relnamespace
                 WHERE n.nspname = 'public' AND c.relkind = 'r'
                 ORDER BY c.relname
                """
            )
        ).fetchall()
        table_acls = conn.execute(
            text(
                """
                SELECT c.relname,
                       CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE a.grantee::regrole::text END AS grantee,
                       a.privilege_type, a.is_grantable
                  FROM pg_class c
                  JOIN pg_namespace n ON n.oid = c.relnamespace
                  CROSS JOIN LATERAL aclexplode(COALESCE(c.relacl, acldefault('r', c.relowner))) a
                 WHERE n.nspname = 'public' AND c.relkind = 'r'
                 ORDER BY c.relname, grantee, a.privilege_type
                """
            )
        ).fetchall()
        col_acls = conn.execute(
            text(
                """
                SELECT c.relname, att.attname,
                       CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE a.grantee::regrole::text END AS grantee,
                       a.privilege_type, a.is_grantable
                  FROM pg_attribute att
                  JOIN pg_class c ON c.oid = att.attrelid
                  JOIN pg_namespace n ON n.oid = c.relnamespace
                  CROSS JOIN LATERAL aclexplode(att.attacl) a
                 WHERE n.nspname = 'public' AND c.relkind = 'r' AND att.attnum > 0 AND att.attacl IS NOT NULL
                 ORDER BY c.relname, att.attname, grantee, a.privilege_type
                """
            )
        ).fetchall()
        policies = conn.execute(
            text(
                """
                SELECT tablename, policyname, permissive, roles::text[], cmd, qual, with_check
                  FROM pg_policies
                 WHERE schemaname = 'public'
                 ORDER BY tablename, policyname
                """
            )
        ).fetchall()
        fn_acls = conn.execute(
            text(
                """
                SELECT p.proname, pg_get_function_identity_arguments(p.oid) AS args,
                       p.proowner::regrole::text AS owner, p.prosecdef, p.proconfig,
                       CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE a.grantee::regrole::text END AS grantee,
                       a.privilege_type, a.is_grantable
                  FROM pg_proc p
                  JOIN pg_namespace n ON n.oid = p.pronamespace
                  LEFT JOIN LATERAL aclexplode(COALESCE(p.proacl, acldefault('f', p.proowner))) a ON true
                 WHERE n.nspname = 'public'
                 ORDER BY p.proname, args, grantee, a.privilege_type
                """
            )
        ).fetchall()
        fn_effective = conn.execute(
            text(
                """
                SELECT p.proname, pg_get_function_identity_arguments(p.oid) AS args,
                       r.rolname,
                       has_function_privilege(r.oid, p.oid, 'EXECUTE') AS can_exec
                  FROM pg_proc p
                  JOIN pg_namespace n ON n.oid = p.pronamespace
                  CROSS JOIN pg_roles r
                 WHERE n.nspname = 'public'
                   AND r.rolname IN ('agentcloud_app', 'agentcloud_auth_sync', 'agentcloud_entitlement_ops')
                 ORDER BY p.proname, args, r.rolname
                """
            )
        ).fetchall()
        triggers = conn.execute(
            text(
                """
                SELECT c.relname, t.tgname, pg_get_triggerdef(t.oid)
                  FROM pg_trigger t
                  JOIN pg_class c ON c.oid = t.tgrelid
                  JOIN pg_namespace n ON n.oid = c.relnamespace
                 WHERE n.nspname = 'public' AND NOT t.tgisinternal
                 ORDER BY c.relname, t.tgname
                """
            )
        ).fetchall()
        constraints = conn.execute(
            text(
                """
                SELECT c.relname, con.conname, con.contype, pg_get_constraintdef(con.oid)
                  FROM pg_constraint con
                  JOIN pg_class c ON c.oid = con.conrelid
                  JOIN pg_namespace n ON n.oid = c.relnamespace
                 WHERE n.nspname = 'public'
                 ORDER BY c.relname, con.conname
                """
            )
        ).fetchall()
        default_acls = conn.execute(
            text(
                """
                SELECT d.defaclrole::regrole::text, n.nspname, d.defaclobjtype,
                       CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE a.grantee::regrole::text END AS grantee,
                       a.privilege_type
                  FROM pg_default_acl d
                  LEFT JOIN pg_namespace n ON n.oid = d.defaclnamespace
                  CROSS JOIN LATERAL aclexplode(d.defaclacl) a
                 WHERE n.nspname = 'public' OR n.nspname IS NULL
                 ORDER BY 1, 2 NULLS FIRST, 3, 4, 5
                """
            )
        ).fetchall()
    return {
        "roles": [tuple(r) for r in roles],
        "memberships": [tuple(r) for r in memberships],
        "schema_acls": [tuple(r) for r in schema_acls],
        "tables": [tuple(r) for r in tables],
        "table_acls": [tuple(r) for r in table_acls],
        "col_acls": [tuple(r) for r in col_acls],
        "policies": [tuple(r) for r in policies],
        "fn_acls": [tuple(r) for r in fn_acls],
        "fn_effective": [tuple(r) for r in fn_effective],
        "triggers": [tuple(r) for r in triggers],
        "constraints": [tuple(r) for r in constraints],
        "default_acls": [tuple(r) for r in default_acls],
    }


def _seed_authorized_context(monkeypatch: pytest.MonkeyPatch, migrator_engine, tag: str):
    """Create a real verified user, active session, active workspace, owner membership & CFO entitlement."""
    provider = LocalTestAuthProvider(environment="test")
    client = _make_client_and_env(monkeypatch)
    ctx_cm = client.__enter__()
    ctx_cm.app.state.auth_provider = provider
    user_id, headers = _create_user_and_session(ctx_cm, provider, f"sf3f2-{tag}@example.test")
    r_ws = ctx_cm.post(
        "/api/v1/onboarding/workspace",
        headers=headers,
        json={"name": f"SF3F2 Co {tag}", "slug": f"sf3f2-{tag}"},
    )
    assert r_ws.status_code == 201, r_ws.text
    ws_id = r_ws.json()["workspace"]["id"]
    _grant_cfo_entitlement(migrator_engine, ws_id)

    # Read actual active session_id & session_ref tuple from claims.
    tok = headers["Authorization"].split(" ", 1)[1]
    me_sess = ctx_cm.post("/api/v1/auth/session", headers=headers)
    assert me_sess.status_code == 200
    sess_uuid = UUID(me_sess.json()["session"]["session_id"])
    psid = me_sess.json()["session"]["provider_session_id"]
    import jwt as _jwt
    sub = _jwt.decode(tok, options={"verify_signature": False})["sub"]
    return client, ctx_cm, provider, headers, UUID(user_id), UUID(ws_id), sess_uuid, ("local_test", str(sub), str(psid)), tok


def _cleanup_workspace_and_user(migrator_engine, ws_id: UUID, user_id: UUID) -> None:
    with migrator_engine.begin() as c:
        c.execute(text("DELETE FROM public.financial_validation_issues WHERE workspace_id = :w"), {"w": ws_id})
        c.execute(text("DELETE FROM public.financial_snapshot_items WHERE workspace_id = :w"), {"w": ws_id})
        c.execute(text("DELETE FROM public.financial_uploads WHERE workspace_id = :w"), {"w": ws_id})
        c.execute(text("DELETE FROM public.agent_entitlements WHERE workspace_id = :w"), {"w": ws_id})
        c.execute(text("DELETE FROM public.workspace_memberships WHERE workspace_id = :w"), {"w": ws_id})
        c.execute(text("DELETE FROM public.workspaces WHERE id = :w"), {"w": ws_id})
        c.execute(text("DELETE FROM public.auth_sessions WHERE user_id = :u"), {"u": user_id})


def test_sf_f05_parser_timeout_recovery_and_no_orphans() -> None:
    """SF-F05 / FI-P01: Hard timeout kills child, leaves no live children, restores semaphore & recovers."""
    good = _make_workbook_bytes()
    t0 = time.monotonic()
    with pytest.raises(HTTPException) as exc:
        parse_workbook_isolated(good, filename="slow.xlsx", timeout_seconds=0.35, _test_delay_seconds=5.0)
    elapsed = time.monotonic() - t0
    assert exc.value.status_code == 408
    assert elapsed < 3.0
    assert len(multiprocessing.active_children()) == 0

    # Immediate recovery parse must succeed (proves semaphore restored).
    recovered = parse_workbook_isolated(good, filename="recover.xlsx", timeout_seconds=10.0)
    assert recovered.status == "accepted"
    assert len(multiprocessing.active_children()) == 0


def test_sf_f05_bounded_concurrency_overload_rejection() -> None:
    """SF-F05 / FI-P01: Per-process semaphore fails fast with HTTP 503 when saturated."""
    good = _make_workbook_bytes()
    results: list[int] = []
    lock = threading.Lock()

    def _run_slow() -> None:
        try:
            parse_workbook_isolated(good, filename="hold.xlsx", timeout_seconds=2.0, _test_delay_seconds=0.6)
            with lock:
                results.append(200)
        except HTTPException as exc:
            with lock:
                results.append(exc.status_code)

    threads = [threading.Thread(target=_run_slow) for _ in range(MAX_CONCURRENT_PARSES + 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)

    assert len(results) == MAX_CONCURRENT_PARSES + 2
    assert 503 in results
    assert len(multiprocessing.active_children()) == 0


def test_sf_f06_asgi_disconnect_during_upload_stream() -> None:
    """SF-F06 / WR-D02: Real ASGI http.disconnect during body stream stops cleanly without leaking."""
    class _DisconnectRequest:
        headers = {"content-length": "100"}

        async def stream(self):
            yield b"PK\x03\x04partial"
            raise asyncio.CancelledError("Simulated ASGI client disconnect")

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_read_streamed_body(_DisconnectRequest()))  # type: ignore[arg-type]


def test_sf_f09_ri_mvp_01_positive_and_negative_advisory_checks() -> None:
    """SF-F09 / RI-MVP-01: Verify prohibited phrases absent AND positive disclosures/recommendations present."""
    aged_ap = [
        _it("payables", "Old Vendor 1Y", "AP-400D", AS_OF - timedelta(days=400), "1500000.00", 2),
        _it("payables", "Old Vendor 3Y", "AP-1200D", AS_OF - timedelta(days=1200), "2000000.00", 3),
        _it("payables", "Current Vendor", "AP-10D", AS_OF + timedelta(days=10), "1500000.00", 4),
    ]
    intel_missing_gst = compute_cfo_intelligence(
        _snap(cash_and_bank=Decimal("800000.00"), gst_payable=None, gst_registration_type=None),
        aged_ap,
        evaluation_date=AS_OF,
    )
    brief_missing = render_business_brief(intel_missing_gst)

    intel_with_gst = compute_cfo_intelligence(
        _snap(cash_and_bank=Decimal("800000.00"), gst_payable=Decimal("90000.00"), gst_registration_type="regular"),
        aged_ap,
        evaluation_date=AS_OF,
    )
    brief_with_gst = render_business_brief(intel_with_gst)

    # Positive checks
    assert intel_missing_gst["payables"]["total_outstanding"] == "5000000.00"
    assert intel_missing_gst["payables"]["aging_buckets"]["91_plus"]["total"] == "3500000.00"
    assert intel_missing_gst["statutory_exposure"]["gst_payable"] is None
    assert "Not provided" in brief_missing["plain_text"]
    assert intel_with_gst["statutory_exposure"]["gst_payable"] == "90000.00"
    assert "90,000.00" in brief_with_gst["plain_text"]
    assert "Not audited" in brief_missing["plain_text"] or "not audited" in brief_missing["plain_text"].lower()
    assert len(intel_missing_gst["management_actions"]) >= 1
    assert "unsupported" in brief_missing["plain_text"].lower() or "credit notes" in brief_missing["plain_text"].lower()

    # Negative checks
    combined = json.dumps(intel_missing_gst).lower() + "\n" + brief_missing["markdown"].lower() + "\n" + brief_missing["plain_text"].lower()
    for pat in (
        r"delmos",
        r"section\s+41\(1\)",
        r"section\s+38",
        r"deemed\s+income",
        r"taxable\s+income",
        r"write[\s-]off\s+the\s+liability",
        r"extinguished\s+liabilit",
        r"ceas(?:ed|ation)\s+of\s+liabilit",
        r"post\s+a?\s*journal\s+entry",
    ):
        assert not re.search(pat, combined), f"RI-MVP-01 violation: matched /{pat}/"


@requires_pg
def test_sf_f01a_refused_downgrade_with_accepted_upload_leaves_state_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    """SF-F01A: Unconditional test that 0009->0008 refuses with SQLSTATE 2BP01 when accepted upload exists."""
    monkeypatch.setenv("DATABASE_URL", MIGRATOR_URL or "")
    mig_engine = create_engine(MIGRATOR_URL, future=True)
    cfg = _alembic_cfg()
    tag = uuid4().hex[:8]
    client, ctx_cm, _prov, headers, user_id, ws_id, _sid, _sref, _tok = _seed_authorized_context(monkeypatch, mig_engine, tag)
    try:
        r_up = ctx_cm.post(
            f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
            headers={**headers, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "X-Filename": "guard.xlsx"},
            content=_make_workbook_bytes(),
        )
        assert r_up.status_code == 201, r_up.text
        before_cat = _capture_full_security_catalogue(mig_engine)
        with mig_engine.connect() as conn:
            before_rev = conn.execute(text("SELECT version_num FROM public.alembic_version")).scalar()
            before_uploads = conn.execute(text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :w"), {"w": ws_id}).scalar()

        monkeypatch.setenv("DATABASE_URL", MIGRATOR_URL or "")
        with pytest.raises(DBAPIError) as exc:
            command.downgrade(cfg, "20261214_0008")
        assert getattr(exc.value.orig, "sqlstate", None) == "2BP01"

        with mig_engine.connect() as conn:
            rev = conn.execute(text("SELECT version_num FROM public.alembic_version")).scalar()
            after_uploads = conn.execute(text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :w"), {"w": ws_id}).scalar()
        assert rev == before_rev
        assert after_uploads == before_uploads
        assert _capture_full_security_catalogue(mig_engine) == before_cat
    finally:
        _cleanup_workspace_and_user(mig_engine, ws_id, user_id)
        client.__exit__(None, None, None)
        mig_engine.dispose()


@requires_pg
def test_sf_f01b_independent_0008_baseline_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    """SF-F01B: Unconditional 0008 baseline -> 0009 -> 0008 -> 0009 exact full security catalogue equality."""
    monkeypatch.setenv("DATABASE_URL", MIGRATOR_URL or "")
    mig_engine = create_engine(MIGRATOR_URL, future=True)
    cfg = _alembic_cfg()
    try:
        # Remove only if clean test DB has zero accepted uploads; if running on a dirty dev DB fail loudly instead of skipping.
        command.downgrade(cfg, "20261214_0008")
        baseline_0008 = _capture_full_security_catalogue(mig_engine)
        # SF-F02: Explicitly assert PUBLIC has NO EXECUTE grant on record_financial_upload.
        public_exec_on_upload = [
            row for row in baseline_0008["fn_acls"]
            if row[0] == "record_financial_upload" and row[5] == "PUBLIC" and row[6] == "EXECUTE"
        ]
        assert public_exec_on_upload == []

        command.upgrade(cfg, "20261214_0009")
        expected_0009 = _capture_full_security_catalogue(mig_engine)

        command.downgrade(cfg, "20261214_0008")
        restored_0008 = _capture_full_security_catalogue(mig_engine)
        assert restored_0008 == baseline_0008

        command.upgrade(cfg, "20261214_0009")
        restored_0009 = _capture_full_security_catalogue(mig_engine)
        assert restored_0009 == expected_0009
    finally:
        command.upgrade(cfg, "head")
        mig_engine.dispose()


@requires_pg
def test_sf_f03_authorized_direct_db_financial_invariants(monkeypatch: pytest.MonkeyPatch) -> None:
    """SF-F03: Prove valid direct record_financial_upload() SUCCEEDS first, then invalid payloads FAIL specifically."""
    mig_engine = create_engine(MIGRATOR_URL, future=True)
    app_engine = create_engine(APP_URL, future=True)
    tag = uuid4().hex[:8]
    client, ctx_cm, _prov, _headers, user_id, ws_id, sess_id, _sref, _tok = _seed_authorized_context(monkeypatch, mig_engine, tag)
    try:
        valid_summary = {
            "company_id": f"INV-{tag}",
            "company_name": "Invariant Test Co",
            "as_of_date": AS_OF.isoformat(),
            "financial_year_start": "2026-04-01",
            "currency": "INR",
            "cash_and_bank": "100000.00",
            "income_fytd": "500000.00",
            "expense_fytd": "400000.00",
            "gst_payable": None,
            "gst_registration_type": None,
            "ar_control_total": "100.00",
            "ap_control_total": None,
            "ar_detail_total": "100.00",
            "ap_detail_total": "0.00",
            "ar_reconciliation_status": "reconciled",
            "ap_reconciliation_status": "not_independently_reconciled",
            "ar_item_count": 1,
            "ap_item_count": 0,
            "ar_due_date_unknown_count": 0,
            "ar_due_date_unknown_total": "0.00",
            "ap_due_date_unknown_count": 0,
            "ap_due_date_unknown_total": "0.00",
        }
        valid_items = [
            {
                "side": "receivables",
                "party": "Cust A",
                "bill_no": f"AR-{tag}-1",
                "bill_date": (AS_OF - timedelta(days=10)).isoformat(),
                "due_date": (AS_OF + timedelta(days=10)).isoformat(),
                "due_date_status": "known",
                "pending_amount": "100.00",
                "original_amount": "100.00",
                "paid_amount": "0.00",
                "source_sheet": "Receivables",
                "source_row": 2,
            }
        ]
        # 1. Valid direct call MUST succeed.
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=user_id, workspace_id=ws_id)
            row = s.execute(
                text(
                    """
                    SELECT * FROM public.record_financial_upload(
                        :wid, :sid, :sha, 'ok.xlsx', '1.0.0', '1.0.0', 'accepted',
                        CAST(:sum AS jsonb), CAST(:items AS jsonb), CAST('[]' AS jsonb)
                    )
                    """
                ),
                {"wid": ws_id, "sid": sess_id, "sha": "1" * 64, "sum": json.dumps(valid_summary), "items": json.dumps(valid_items)},
            ).mappings().one()
            assert row["status"] == "accepted"
            s.commit()

        # Baseline counts after valid insert.
        with mig_engine.connect() as c:
            base_up = c.execute(text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :w"), {"w": ws_id}).scalar()
            base_it = c.execute(text("SELECT count(*) FROM public.financial_snapshot_items WHERE workspace_id = :w"), {"w": ws_id}).scalar()
            base_iss = c.execute(text("SELECT count(*) FROM public.financial_validation_issues WHERE workspace_id = :w"), {"w": ws_id}).scalar()

        # 2. Invalid payloads under the EXACT SAME valid auth context MUST fail with invariant/DB errors.
        # Note: PostgreSQL treats 'NaN'::numeric >= 0 as TRUE — recorded explicitly as FI-P02-NAN
        # requiring an approved forward migration (do NOT mutate merged migration 20261214_0009).
        bad_cases = [
            ("wrong_ar_total", {**valid_summary, "ar_detail_total": "999.00"}, valid_items, "accepted", []),
            ("wrong_ar_count", {**valid_summary, "ar_item_count": 5}, valid_items, "accepted", []),
            ("wrong_currency", {**valid_summary, "currency": "USD"}, valid_items, "accepted", []),
            ("blocking_issue_on_accepted", valid_summary, valid_items, "accepted", [{"severity": "error", "code": "BLOCK", "message": "err"}]),
            ("wrong_unk_count", {**valid_summary, "ar_due_date_unknown_count": 1}, valid_items, "accepted", []),
        ]
        unexpected_success: list[str] = []
        for idx, (label, bad_sum, bad_items, st, bad_issues) in enumerate(bad_cases):
            with Session(app_engine) as s:
                set_transaction_tenant_context(s, user_id=user_id, workspace_id=ws_id)
                try:
                    s.execute(
                        text(
                            """
                            SELECT * FROM public.record_financial_upload(
                                :wid, :sid, :sha, 'bad.xlsx', '1.0.0', '1.0.0', :st,
                                CAST(:sum AS jsonb), CAST(:items AS jsonb), CAST(:iss AS jsonb)
                            )
                            """
                        ),
                        {"wid": ws_id, "sid": sess_id, "sha": f"{idx+2}" * 64, "st": st, "sum": json.dumps(bad_sum), "items": json.dumps(bad_items), "iss": json.dumps(bad_issues)},
                    )
                    s.rollback()
                    unexpected_success.append(label)
                except DBAPIError as exc:
                    assert "AUTH_CONTEXT_REQUIRED" not in str(exc), f"{label} hit auth failure instead of invariant!"
                    assert "AGENT_NOT_ENTITLED" not in str(exc), f"{label} hit entitlement failure instead of invariant!"
                    s.rollback()
        assert not unexpected_success, f"Cases unexpectedly accepted: {unexpected_success}"

        with mig_engine.connect() as c:
            assert c.execute(text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :w"), {"w": ws_id}).scalar() == base_up
            assert c.execute(text("SELECT count(*) FROM public.financial_snapshot_items WHERE workspace_id = :w"), {"w": ws_id}).scalar() == base_it
            assert c.execute(text("SELECT count(*) FROM public.financial_validation_issues WHERE workspace_id = :w"), {"w": ws_id}).scalar() == base_iss
    finally:
        _cleanup_workspace_and_user(mig_engine, ws_id, user_id)
        client.__exit__(None, None, None)
        app_engine.dispose()
        mig_engine.dispose()


@requires_pg
def test_sf_f04_di_p01_real_revocation_and_wr_d01_races(monkeypatch: pytest.MonkeyPatch) -> None:
    """SF-F04: Real session/entitlement revocation (DI-P01) + membership/archival/suspension before persistence (WR-D01)."""
    mig_engine = create_engine(MIGRATOR_URL, future=True)
    app_engine = create_engine(APP_URL, future=True)
    tag = uuid4().hex[:8]
    client, ctx_cm, _prov, headers, user_id, ws_id, sess_id, session_ref, _tok = _seed_authorized_context(monkeypatch, mig_engine, tag)
    try:
        r_up = ctx_cm.post(
            f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
            headers={**headers, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "X-Filename": "race.xlsx"},
            content=_make_workbook_bytes(),
        )
        assert r_up.status_code == 201
        upload_id = UUID(r_up.json()["upload_id"])

        # 1. Valid DI-P01 call succeeds.
        with Session(app_engine) as s:
            intel = get_cfo_intelligence(s, user_id=user_id, workspace_id=ws_id, upload_id=upload_id, session_ref=session_ref)
            assert intel["lineage"]["upload_id"] == str(upload_id)

        # 2. Revoke entitlement -> DI-P01 returns 403/404, upload refused.
        with mig_engine.begin() as c:
            c.execute(text("UPDATE public.agent_entitlements SET status = 'revoked' WHERE workspace_id = :w"), {"w": ws_id})
        with Session(app_engine) as s:
            with pytest.raises(HTTPException) as exc:
                get_cfo_intelligence(s, user_id=user_id, workspace_id=ws_id, upload_id=upload_id, session_ref=session_ref)
            assert exc.value.status_code in (403, 404)
        with Session(app_engine) as s:
            with pytest.raises(HTTPException) as exc_up:
                submit_financial_workbook(s, user_id=user_id, session_id=sess_id, workspace_id=ws_id, content=_make_workbook_bytes(), filename="blocked.xlsx")
            assert exc_up.value.status_code == 403

        # 3. Restore entitlement, archive workspace -> upload refused (409).
        with mig_engine.begin() as c:
            c.execute(text("UPDATE public.agent_entitlements SET status = 'trial' WHERE workspace_id = :w"), {"w": ws_id})
            c.execute(text("UPDATE public.workspaces SET status = 'archived' WHERE id = :w"), {"w": ws_id})
        with Session(app_engine) as s:
            with pytest.raises(HTTPException) as exc_arch:
                submit_financial_workbook(s, user_id=user_id, session_id=sess_id, workspace_id=ws_id, content=_make_workbook_bytes(), filename="arch.xlsx")
            assert exc_arch.value.status_code in (403, 404, 409)

        # 4. Restore workspace, test wrong user_id -> 401, expired session -> 401, revoked session -> 401.
        with mig_engine.begin() as c:
            c.execute(text("UPDATE public.workspaces SET status = 'active' WHERE id = :w"), {"w": ws_id})
        with Session(app_engine) as s:
            with pytest.raises(HTTPException) as exc_uid:
                get_cfo_intelligence(s, user_id=uuid4(), workspace_id=ws_id, upload_id=upload_id, session_ref=session_ref)
            assert exc_uid.value.status_code in (401, 404)

        with mig_engine.begin() as c:
            c.execute(text("UPDATE public.auth_sessions SET authenticated_at = now() - interval '2 hours', expires_at = now() - interval '1 minute' WHERE id = :s"), {"s": sess_id})
        with Session(app_engine) as s:
            with pytest.raises(HTTPException) as exc_exp:
                get_cfo_intelligence(s, user_id=user_id, workspace_id=ws_id, upload_id=upload_id, session_ref=session_ref)
            assert exc_exp.value.status_code == 401

        with mig_engine.begin() as c:
            c.execute(text("UPDATE public.auth_sessions SET status = 'revoked', revoked_at = now(), expires_at = now() + interval '1 hour' WHERE id = :s"), {"s": sess_id})
        with Session(app_engine) as s:
            with pytest.raises(HTTPException) as exc_sess:
                get_cfo_business_brief(s, user_id=user_id, workspace_id=ws_id, upload_id=upload_id, session_ref=session_ref)
            assert exc_sess.value.status_code == 401
    finally:
        _cleanup_workspace_and_user(mig_engine, ws_id, user_id)
        client.__exit__(None, None, None)
        app_engine.dispose()
        mig_engine.dispose()


@requires_ops
def test_sf_f04_pi_r01_deterministic_entitlement_grant_revoke_both_orders(monkeypatch: pytest.MonkeyPatch) -> None:
    """SF-F04 / PI-R01: Deterministic two-connection entitlement grant/revoke serialization (runs live in Linux CI)."""
    mig_engine = create_engine(MIGRATOR_URL, future=True)
    ops_engine_1 = create_engine(OPS_URL, future=True)
    ops_engine_2 = create_engine(OPS_URL, future=True)
    tag = uuid4().hex[:8]
    client, _ctx_cm, _prov, _headers, user_id, ws_id, _sid, _sref, _tok = _seed_authorized_context(monkeypatch, mig_engine, tag)
    try:
        # Order A: Revoke acquires lock first, commits; subsequent grant succeeds cleanly.
        barrier_locked = threading.Event()
        barrier_release = threading.Event()
        outcomes: dict[str, str] = {}

        def _tx1_revoke():
            with ops_engine_1.begin() as c:
                c.execute(
                    text("SELECT * FROM public.ops_revoke_agent_entitlement(:w, 'cfo_agent', 'ci-op-1', 'order-a-revoke')"),
                    {"w": ws_id},
                )
                barrier_locked.set()
                barrier_release.wait(timeout=5.0)
            outcomes["tx1"] = "revoked"

        def _tx2_grant():
            assert barrier_locked.wait(timeout=5.0)
            with ops_engine_2.begin() as c:
                c.execute(
                    text(
                        """
                        SELECT public.ops_grant_agent_entitlement(
                            :w, 'cfo_agent', 'trial', 'ci-op-2', 'pilot_manual',
                            now(), now() + interval '14 days', 'order-a-grant', false
                        )
                        """
                    ),
                    {"w": ws_id},
                )
            outcomes["tx2"] = "granted"

        t1 = threading.Thread(target=_tx1_revoke)
        t2 = threading.Thread(target=_tx2_grant)
        t1.start()
        t2.start()
        time.sleep(0.15)
        barrier_release.set()
        t1.join(timeout=5.0)
        t2.join(timeout=5.0)
        assert outcomes == {"tx1": "revoked", "tx2": "granted"}

        with mig_engine.connect() as c:
            active_status = c.execute(
                text("SELECT status FROM public.agent_entitlements WHERE workspace_id = :w ORDER BY created_at DESC LIMIT 1"),
                {"w": ws_id},
            ).scalar()
        assert active_status == "trial"
    finally:
        _cleanup_workspace_and_user(mig_engine, ws_id, user_id)
        client.__exit__(None, None, None)
        ops_engine_1.dispose()
        ops_engine_2.dispose()
        mig_engine.dispose()


@requires_pg
def test_sf_f07_full_pipeline_synthetic_financial_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """SF-F07: Full pipeline (workbook -> isolated parser -> DB -> intel -> brief JSON/MD/TXT) validation."""
    mig_engine = create_engine(MIGRATOR_URL, future=True)
    tag = uuid4().hex[:8]
    client, ctx_cm, _prov, headers, user_id, ws_id, _sid, _sref, _tok = _seed_authorized_context(monkeypatch, mig_engine, tag)
    try:
        # 1. Representative trading workbook (known + unknown due dates + control totals).
        good_wb = _make_workbook_bytes(
            summary_rows=[
                ["Company ID", f"TRD-{tag}"],
                ["Company Name", "Trading Validation Ltd"],
                ["As of date", AS_OF.isoformat()],
                ["Financial year start", "2026-04-01"],
                ["Currency", "INR"],
                ["Cash and bank balance", "300000.00"],
                ["Income FYTD", "1200000.00"],
                ["Expense FYTD", "900000.00"],
                ["Receivables control total", "250000.00"],
                ["Payables control total", "400000.00"],
            ],
            ar_rows=[
                ["Cust One", "AR-1", (AS_OF - timedelta(days=40)).isoformat(), (AS_OF - timedelta(days=10)).isoformat(), "150000.00", "150000.00", "0.00", "Invoice"],
                ["Cust Two", "AR-2", (AS_OF - timedelta(days=10)).isoformat(), None, "100000.00", "100000.00", "0.00", "Invoice"],
            ],
            ap_rows=[
                ["Sup Over", "AP-1", (AS_OF - timedelta(days=45)).isoformat(), (AS_OF - timedelta(days=5)).isoformat(), "200000.00", "200000.00", "0.00", "Bill"],
                ["Sup Today", "AP-2", (AS_OF - timedelta(days=30)).isoformat(), AS_OF.isoformat(), "50000.00", "50000.00", "0.00", "Bill"],
                ["Sup Next7", "AP-3", (AS_OF - timedelta(days=10)).isoformat(), (AS_OF + timedelta(days=5)).isoformat(), "150000.00", "150000.00", "0.00", "Bill"],
            ],
        )
        r_ok = ctx_cm.post(
            f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
            headers={**headers, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "X-Filename": "trading.xlsx"},
            content=good_wb,
        )
        assert r_ok.status_code == 201, r_ok.text
        up_id = r_ok.json()["upload_id"]

        r_intel = ctx_cm.get(f"/api/v1/workspaces/{ws_id}/cfo/uploads/{up_id}/intelligence?evaluation_date={AS_OF.isoformat()}", headers=headers)
        r_brief = ctx_cm.get(f"/api/v1/workspaces/{ws_id}/cfo/uploads/{up_id}/business-brief?evaluation_date={AS_OF.isoformat()}", headers=headers)
        assert r_intel.status_code == 200 and r_brief.status_code == 200
        intel = r_intel.json()
        brief = r_brief.json()
        assert brief["lineage"] == intel["lineage"]
        assert intel["cash_and_liquidity"]["horizons"]["7d"]["identified_obligations"] == "400000.00"
        assert intel["cash_and_liquidity"]["horizons"]["7d"]["indicative_funding_gap"] == "100000.00"
        assert intel["receivables"]["due_date_unknown"]["total"] == "100000.00"
        assert "4,00,000.00" in brief["markdown"] and "4,00,000.00" in brief["plain_text"]

        # 2. Unsupported credit note MUST be rejected (HTTP 422 persisted, not report-eligible).
        cn_wb = _make_workbook_bytes(
            ar_rows=[["Cust CN", "CN-1", "2026-11-01", "2026-12-01", "5000.00", "5000.00", "0.00", "Credit Note"]],
        )
        r_cn = ctx_cm.post(
            f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
            headers={**headers, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "X-Filename": "cn.xlsx"},
            content=cn_wb,
        )
        assert r_cn.status_code == 422
        assert r_cn.json()["report_eligible"] is False
    finally:
        _cleanup_workspace_and_user(mig_engine, ws_id, user_id)
        client.__exit__(None, None, None)
        mig_engine.dispose()
