"""Phase R2 Slice 1 — CFO-17 early-warning signals & CFO-18 action management tests."""

from __future__ import annotations

import os
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.auth.local_test_provider import LocalTestAuthProvider
from app.cfo.actions import (
    OPEN_TASK_STATES,
    PERMITTED_TASK_TRANSITIONS,
    VALID_OUTCOME_STATES,
    VALID_RECOMMENDATION_STATES,
    VALID_TASK_STATES,
    _parse_finite_money,
)
from app.main import create_app
from tests.test_financial_ingestion_3c import _grant_cfo_entitlement, _make_workbook_bytes

APP_URL = os.environ.get("POSTGRES_TEST_APP_URL")
MIGRATOR_URL = os.environ.get("POSTGRES_TEST_MIGRATOR_URL")
AUTH_SYNC_URL = os.environ.get("POSTGRES_TEST_AUTH_SYNC_URL")

requires_pg = pytest.mark.skipif(
    not (APP_URL and MIGRATOR_URL and AUTH_SYNC_URL),
    reason="PostgreSQL test URLs not configured.",
)


# ---------------------------------------------------------------------------
# Pure unit tests (no database required)
# ---------------------------------------------------------------------------


def test_cfo18_state_sets_and_transitions_match_spec() -> None:
    assert VALID_RECOMMENDATION_STATES == {"awaiting_decision", "approved", "deferred", "rejected"}
    assert VALID_TASK_STATES == {
        "awaiting_acceptance",
        "active",
        "blocked",
        "completion_claimed",
        "returned",
        "independently_verified",
        "closed",
        "cancelled",
        "reopened",
    }
    assert VALID_OUTCOME_STATES == {
        "immature",
        "unverified",
        "verified_favourable",
        "verified_adverse",
        "unchanged",
        "disputed",
    }
    assert OPEN_TASK_STATES == VALID_TASK_STATES - {"closed", "cancelled"}
    # Cannot jump directly from awaiting_acceptance to closed or independently_verified.
    assert "closed" not in PERMITTED_TASK_TRANSITIONS["awaiting_acceptance"]
    assert "independently_verified" not in PERMITTED_TASK_TRANSITIONS["awaiting_acceptance"]
    # Closed actions can only reopen.
    assert PERMITTED_TASK_TRANSITIONS["closed"] == frozenset({"reopened"})


@pytest.mark.parametrize("bad_val", ["NaN", "Infinity", "-Infinity", "12.345", "abc", "1e5"])
def test_finite_money_guard_rejects_invalid_values(bad_val: str) -> None:
    if bad_val == "1e5":
        # 1e5 is valid Decimal finite integer exponent; only reject non-finite or >2 decimal places.
        assert _parse_finite_money(bad_val, field_name="amount") == Decimal("100000.00")
        return
    with pytest.raises(HTTPException) as exc:
        _parse_finite_money(bad_val, field_name="amount")
    assert exc.value.status_code == 422


def test_finite_money_guard_accepts_none_and_quantizes() -> None:
    assert _parse_finite_money(None, field_name="amount") is None
    assert _parse_finite_money("", field_name="amount") is None
    assert _parse_finite_money("2500.5", field_name="amount") == Decimal("2500.50")


# ---------------------------------------------------------------------------
# PostgreSQL 16 integration, RLS & CR-18-04 enforcement tests
# ---------------------------------------------------------------------------


@requires_pg
def test_cfo17_cfo18_persistence_idempotency_independence_and_rls(monkeypatch) -> None:
    assert APP_URL and MIGRATOR_URL and AUTH_SYNC_URL
    monkeypatch.setenv("AGENTCLOUD_ENV", "test")
    monkeypatch.setenv("AUTH_PROVIDER", "local_test")
    monkeypatch.setenv("DATABASE_URL", APP_URL)
    monkeypatch.setenv("AUTH_SYNC_DATABASE_URL", AUTH_SYNC_URL)

    app = create_app()
    mig_eng = create_engine(MIGRATOR_URL)
    created_ws_ids: list[str] = []
    created_user_ids: list[str] = []

    try:
        # 1. Verify FORCE RLS and zero DELETE privileges on all 3 new tables.
        with mig_eng.connect() as conn:
            for tbl in ("cfo_warning_signals", "cfo_management_actions", "cfo_action_history"):
                rls = conn.execute(
                    text(
                        "SELECT relrowsecurity, relforcerowsecurity "
                        "FROM pg_class WHERE relname = :t AND relnamespace = 'public'::regnamespace"
                    ),
                    {"t": tbl},
                ).first()
                assert rls == (True, True), f"FORCE RLS missing on {tbl}"
                can_del = conn.execute(
                    text("SELECT has_table_privilege('agentcloud_app', :t, 'DELETE')"),
                    {"t": f"public.{tbl}"},
                ).scalar()
                assert can_del is False, f"agentcloud_app must not have DELETE on {tbl}"

        with TestClient(app) as client:
            provider: LocalTestAuthProvider = app.state.auth_provider
            owner_tok = provider.mint_test_token(
                subject=f"owner-{uuid4()}", session_id=str(uuid4()), email=f"o-{uuid4()}@example.test"
            )
            reviewer_tok = provider.mint_test_token(
                subject=f"rev-{uuid4()}", session_id=str(uuid4()), email=f"r-{uuid4()}@example.test"
            )
            other_tok = provider.mint_test_token(
                subject=f"other-{uuid4()}", session_id=str(uuid4()), email=f"x-{uuid4()}@example.test"
            )

            s_owner = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {owner_tok}"}).json()
            s_rev = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {reviewer_tok}"}).json()
            s_other = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {other_tok}"}).json()

            owner_uid = s_owner["user"]["id"]
            rev_uid = s_rev["user"]["id"]
            rev_email = s_rev["user"]["email"]
            created_user_ids.extend([owner_uid, rev_uid, s_other["user"]["id"]])

            # Create Workspace A & Workspace B.
            r_ws_a = client.post(
                "/api/v1/onboarding/workspace",
                headers={"Authorization": f"Bearer {owner_tok}"},
                json={"name": "R2 Test WS A", "slug": f"r2-a-{uuid4().hex[:8]}"},
            )
            assert r_ws_a.status_code == 201, r_ws_a.text
            ws_a = r_ws_a.json()["workspace"]["id"]
            r_ws_b = client.post(
                "/api/v1/onboarding/workspace",
                headers={"Authorization": f"Bearer {other_tok}"},
                json={"name": "R2 Test WS B", "slug": f"r2-b-{uuid4().hex[:8]}"},
            )
            assert r_ws_b.status_code == 201, r_ws_b.text
            ws_b = r_ws_b.json()["workspace"]["id"]
            created_ws_ids.extend([ws_a, ws_b])

            _grant_cfo_entitlement(mig_eng, ws_a)
            _grant_cfo_entitlement(mig_eng, ws_b)

            # Add Reviewer as active admin in Workspace A.
            add_res = client.post(
                f"/api/v1/workspaces/{ws_a}/members",
                headers={"Authorization": f"Bearer {owner_tok}"},
                json={"email": rev_email, "role": "admin"},
            )
            assert add_res.status_code in (200, 201), add_res.text

            # Upload synthetic workbook to WS A.
            wb = _make_workbook_bytes()
            up_res = client.post(
                f"/api/v1/workspaces/{ws_a}/financial-ingestion/uploads",
                headers={
                    "Authorization": f"Bearer {owner_tok}",
                    "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "X-Filename": "r2_test.xlsx",
                },
                content=wb,
            )
            assert up_res.status_code == 201, up_res.text
            upload_id = up_res.json()["upload_id"]

            # Sync warnings & actions twice -> second sync creates 0 duplicates!
            s1 = client.post(
                f"/api/v1/workspaces/{ws_a}/cfo/uploads/{upload_id}/sync-warnings-actions",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert s1.status_code == 200, s1.text
            d1 = s1.json()
            assert d1["warnings_created"] >= 1
            assert d1["actions_created"] >= 1

            s2 = client.post(
                f"/api/v1/workspaces/{ws_a}/cfo/uploads/{upload_id}/sync-warnings-actions",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert s2.status_code == 200, s2.text
            d2 = s2.json()
            assert d2["warnings_created"] == 0
            assert d2["actions_created"] == 0

            # Acknowledge first warning.
            warns = client.get(
                f"/api/v1/workspaces/{ws_a}/cfo/warnings",
                headers={"Authorization": f"Bearer {owner_tok}"},
            ).json()["warnings"]
            w0 = warns[0]
            ack = client.post(
                f"/api/v1/workspaces/{ws_a}/cfo/warnings/{w0['id']}/acknowledge",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert ack.status_code == 200 and ack.json()["status"] == "acknowledged"

            # Cross-workspace isolation: WS B cannot see WS A warnings or actions!
            b_warns = client.get(
                f"/api/v1/workspaces/{ws_b}/cfo/warnings",
                headers={"Authorization": f"Bearer {other_tok}"},
            ).json()["warnings"]
            b_acts = client.get(
                f"/api/v1/workspaces/{ws_b}/cfo/actions",
                headers={"Authorization": f"Bearer {other_tok}"},
            ).json()["actions"]
            assert b_warns == []
            assert b_acts == []

            # Action lifecycle + CR-18-04 self-approval block + MC-18-04 original due date preservation.
            acts = client.get(
                f"/api/v1/workspaces/{ws_a}/cfo/actions",
                headers={"Authorization": f"Bearer {owner_tok}"},
            ).json()["actions"]
            aid = acts[0]["id"]

            # Approve recommendation.
            dec = client.patch(
                f"/api/v1/workspaces/{ws_a}/cfo/actions/{aid}/decision",
                headers={"Authorization": f"Bearer {owner_tok}"},
                json={"recommendation_state": "approved", "reason": "Approved for immediate execution."},
            )
            assert dec.status_code == 200 and dec.json()["recommendation_state"] == "approved"

            # Accept & start as owner with initial due date.
            due1 = (date.today() + timedelta(days=5)).isoformat()
            due2 = (date.today() + timedelta(days=10)).isoformat()
            t1 = client.patch(
                f"/api/v1/workspaces/{ws_a}/cfo/actions/{aid}/transition",
                headers={"Authorization": f"Bearer {owner_tok}"},
                json={"task_state": "active", "reason": "Owner accepted.", "owner_user_id": owner_uid, "current_due_date": due1},
            )
            assert t1.status_code == 200 and t1.json()["original_due_date"] == due1

            # Revise due date -> original_due_date MUST remain due1!
            t2 = client.patch(
                f"/api/v1/workspaces/{ws_a}/cfo/actions/{aid}/transition",
                headers={"Authorization": f"Bearer {owner_tok}"},
                json={"task_state": "completion_claimed", "reason": "Work finished.", "current_due_date": due2},
            )
            assert t2.status_code == 200
            assert t2.json()["original_due_date"] == due1
            assert t2.json()["current_due_date"] == due2
            assert t2.json()["completion_claimed_at"] is not None

            # CR-18-04: Owner self-verification MUST be blocked with 403!
            self_v = client.patch(
                f"/api/v1/workspaces/{ws_a}/cfo/actions/{aid}/transition",
                headers={"Authorization": f"Bearer {owner_tok}"},
                json={"task_state": "independently_verified", "reason": "Self verify attempt."},
            )
            assert self_v.status_code == 403

            self_out = client.patch(
                f"/api/v1/workspaces/{ws_a}/cfo/actions/{aid}/outcome",
                headers={"Authorization": f"Bearer {owner_tok}"},
                json={"outcome_state": "verified_favourable", "verified_outcome_amount": "15000.00"},
            )
            assert self_out.status_code == 403

            # Independent reviewer CAN verify, record outcome, and close!
            rv = client.patch(
                f"/api/v1/workspaces/{ws_a}/cfo/actions/{aid}/transition",
                headers={"Authorization": f"Bearer {reviewer_tok}"},
                json={
                    "task_state": "independently_verified",
                    "reason": "Evidence checked against bank statement.",
                    "evidence_reference": "BANK-REF-001",
                },
            )
            assert rv.status_code == 200
            assert rv.json()["independent_reviewer_user_id"] == rev_uid
            assert rv.json()["evidence_accepted_at"] is not None

            ro = client.patch(
                f"/api/v1/workspaces/{ws_a}/cfo/actions/{aid}/outcome",
                headers={"Authorization": f"Bearer {reviewer_tok}"},
                json={
                    "outcome_state": "verified_favourable",
                    "verified_outcome_amount": "15000.00",
                    "outcome_note": "Confirmed realized cash inflow.",
                },
            )
            assert ro.status_code == 200 and ro.json()["verified_outcome_amount"] == "15000.00"

            cl = client.patch(
                f"/api/v1/workspaces/{ws_a}/cfo/actions/{aid}/transition",
                headers={"Authorization": f"Bearer {reviewer_tok}"},
                json={"task_state": "closed", "reason": "Closure authorized."},
            )
            assert cl.status_code == 200 and cl.json()["closed_at"] is not None

            hist = client.get(
                f"/api/v1/workspaces/{ws_a}/cfo/actions/{aid}/history",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert hist.status_code == 200
            assert len(hist.json()["history"]) >= 6
    finally:
        with mig_eng.begin() as conn:
            # cfo_* tables have FORCE RLS with no DELETE policy (agentcloud_migrator has NOBYPASSRLS);
            # TRUNCATE is an owner-level operation so it cleanly resets the isolated test DB tables.
            conn.execute(
                text(
                    "TRUNCATE TABLE public.cfo_action_history, "
                    "public.cfo_management_actions, public.cfo_warning_signals"
                )
            )
            for ws_id in created_ws_ids:
                conn.execute(text("DELETE FROM public.financial_validation_issues WHERE workspace_id = :w"), {"w": ws_id})
                conn.execute(text("DELETE FROM public.financial_snapshot_items WHERE workspace_id = :w"), {"w": ws_id})
                conn.execute(text("DELETE FROM public.financial_uploads WHERE workspace_id = :w"), {"w": ws_id})
                conn.execute(text("DELETE FROM public.agent_entitlements WHERE workspace_id = :w"), {"w": ws_id})
                conn.execute(text("DELETE FROM public.workspace_memberships WHERE workspace_id = :w"), {"w": ws_id})
                conn.execute(text("DELETE FROM public.workspaces WHERE id = :w"), {"w": ws_id})
            for uid in created_user_ids:
                conn.execute(text("DELETE FROM public.auth_sessions WHERE user_id = :u"), {"u": uid})
        mig_eng.dispose()


@requires_pg
def test_migration_0013_writer_rls_and_infinity_guards() -> None:
    """Verify migration 20261225_0013 enforces writer-only RLS and rejects Infinity/-Infinity."""
    assert APP_URL and MIGRATOR_URL
    mig_eng = create_engine(MIGRATOR_URL)
    app_eng = create_engine(APP_URL)
    try:
        with mig_eng.connect() as conn:
            owner = conn.execute(
                text(
                    "SELECT pg_get_userbyid(p.proowner) "
                    "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                    "WHERE n.nspname = 'public' AND p.proname = 'is_active_entitled_cfo_writer'"
                )
            ).scalar()
            assert owner == "agentcloud_security_definer"
            app_exec = conn.execute(
                text("SELECT has_function_privilege('agentcloud_app', 'public.is_active_entitled_cfo_writer(uuid)', 'EXECUTE')")
            ).scalar()
            assert app_exec is True
            sync_exec = conn.execute(
                text("SELECT has_function_privilege('agentcloud_auth_sync', 'public.is_active_entitled_cfo_writer(uuid)', 'EXECUTE')")
            ).scalar()
            assert sync_exec is False

            for tbl, cname in (
                ("cfo_management_actions", "ck_cfo_ma_expected_finite"),
                ("cfo_management_actions", "ck_cfo_ma_verified_finite"),
                ("cfo_compliance_obligations", "ck_cfo_co_exposure_finite"),
            ):
                condef = conn.execute(
                    text(
                        "SELECT pg_get_constraintdef(c.oid) "
                        "FROM pg_constraint c "
                        "JOIN pg_class t ON t.oid = c.conrelid "
                        "JOIN pg_namespace n ON n.oid = t.relnamespace "
                        "WHERE n.nspname = 'public' AND t.relname = :t AND c.conname = :cname"
                    ),
                    {"t": tbl, "cname": cname},
                ).scalar()
                assert condef is not None, f"Missing constraint {cname} on {tbl}"
                for marker in ("NaN", "Infinity", "-Infinity"):
                    assert marker in condef, f"{cname} missing {marker}: {condef}"

        # Confirm writer RLS helper fails closed without active writer context.
        with app_eng.connect() as conn:
            assert conn.execute(text("SELECT public.is_active_entitled_cfo_writer(:w)"), {"w": str(uuid4())}).scalar() is False
    finally:
        app_eng.dispose()
        mig_eng.dispose()
