"""Migration 20261214_0010 acceptance tests (FI-P02-NAN, FI-P02-PREC) + DI-P01 mid-calc revocation + PI-R01 reverse order."""

from __future__ import annotations

import json
import os
import threading
from datetime import date, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

import app.cfo.service as cfo_service
from app.cfo.service import get_cfo_business_brief, get_cfo_intelligence
from app.db.context import set_transaction_tenant_context
from tests.test_financial_ingestion_3c import _make_workbook_bytes
from tests.test_phase_3f2_acceptance import (
    _capture_full_security_catalogue,
    _cleanup_workspace_and_user,
    _seed_authorized_context,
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

_FU_COLS = [
    ("ck_fu_cash_and_bank_finite", "cash_and_bank"),
    ("ck_fu_income_fytd_finite", "income_fytd"),
    ("ck_fu_expense_fytd_finite", "expense_fytd"),
    ("ck_fu_gst_payable_finite", "gst_payable"),
    ("ck_fu_ar_control_total_finite", "ar_control_total"),
    ("ck_fu_ap_control_total_finite", "ap_control_total"),
    ("ck_fu_ar_detail_total_finite", "ar_detail_total"),
    ("ck_fu_ap_detail_total_finite", "ap_detail_total"),
    ("ck_fu_ar_due_date_unknown_total_finite", "ar_due_date_unknown_total"),
    ("ck_fu_ap_due_date_unknown_total_finite", "ap_due_date_unknown_total"),
]
_FSI_COLS = [
    ("ck_fsi_pending_amount_finite", "pending_amount"),
    ("ck_fsi_original_amount_finite", "original_amount"),
    ("ck_fsi_paid_amount_finite", "paid_amount"),
]


def _cfg() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    c = Config()
    c.set_main_option("script_location", str(backend_dir / "migrations"))
    c.set_main_option("sqlalchemy.url", MIGRATOR_URL or "")
    return c


@requires_pg
def test_0010_roundtrip_and_exact_catalogue_equality(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prove 0009 -> 0010 -> 0009 -> 0010 exact security catalogue equality & explicit PUBLIC restriction."""
    monkeypatch.setenv("DATABASE_URL", MIGRATOR_URL or "")
    mig = create_engine(MIGRATOR_URL, future=True)
    cfg = _cfg()
    try:
        # Ensure baseline is captured at exact 20261214_0010 even when head has later migrations.
        command.downgrade(cfg, "20261214_0010")
        cat_0010_a = _capture_full_security_catalogue(mig)
        public_exec = [
            r for r in cat_0010_a["fn_acls"]
            if r[0] == "record_financial_upload" and r[5] == "PUBLIC" and r[6] == "EXECUTE"
        ]
        assert public_exec == []

        command.downgrade(cfg, "20261214_0009")
        cat_0009_a = _capture_full_security_catalogue(mig)

        command.upgrade(cfg, "20261214_0010")
        cat_0010_b = _capture_full_security_catalogue(mig)
        assert cat_0010_b == cat_0010_a

        command.downgrade(cfg, "20261214_0009")
        cat_0009_b = _capture_full_security_catalogue(mig)
        assert cat_0009_b == cat_0009_a
    finally:
        command.upgrade(cfg, "head")
        mig.dispose()


@requires_pg
def test_0010_authorized_direct_persistence_nan_prec_and_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prove valid boundaries (0.00, 0.01, max, NULL) succeed and NaN/Inf/1.234/1e5/wrong-type fail with unchanged tables."""
    mig = create_engine(MIGRATOR_URL, future=True)
    app = create_engine(APP_URL, future=True)
    tag = uuid4().hex[:8]
    client, _ctx, _prov, _hdrs, user_id, ws_id, sess_id, _sref, _tok = _seed_authorized_context(monkeypatch, mig, tag)
    try:
        base_summary = {
            "company_id": f"M10-{tag}",
            "company_name": "Mig 0010 Test Co",
            "as_of_date": AS_OF.isoformat(),
            "financial_year_start": "2026-04-01",
            "currency": "INR",
            "cash_and_bank": "9999999999999999.99",
            "income_fytd": "0.01",
            "expense_fytd": "0.00",
            "gst_payable": None,
            "gst_registration_type": None,
            "ar_control_total": "0.01",
            "ap_control_total": None,
            "ar_detail_total": "0.01",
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
        base_items = [
            {
                "side": "receivables",
                "party": "Boundary Cust",
                "bill_no": f"B-{tag}-1",
                "bill_date": (AS_OF - timedelta(days=5)).isoformat(),
                "due_date": (AS_OF + timedelta(days=5)).isoformat(),
                "due_date_status": "known",
                "pending_amount": "0.01",
                "original_amount": "0.01",
                "paid_amount": "0.00",
                "source_sheet": "Receivables",
                "source_row": 2,
            }
        ]
        # Valid boundary values MUST succeed.
        with Session(app) as s:
            set_transaction_tenant_context(s, user_id=user_id, workspace_id=ws_id)
            res = s.execute(
                text(
                    "SELECT * FROM public.record_financial_upload(:w, :s, :sha, 'b.xlsx', '1.0.0', '1.0.0', 'accepted', CAST(:sum AS jsonb), CAST(:it AS jsonb), '[]'::jsonb)"
                ),
                {"w": ws_id, "s": sess_id, "sha": "a" * 64, "sum": json.dumps(base_summary), "it": json.dumps(base_items)},
            ).mappings().one()
            assert res["status"] == "accepted"
            s.commit()

        def _counts() -> tuple[int, int, int, int]:
            with mig.connect() as c:
                return (
                    int(c.execute(text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :w"), {"w": ws_id}).scalar() or 0),
                    int(c.execute(text("SELECT count(*) FROM public.financial_snapshot_items WHERE workspace_id = :w"), {"w": ws_id}).scalar() or 0),
                    int(c.execute(text("SELECT count(*) FROM public.financial_validation_issues WHERE workspace_id = :w"), {"w": ws_id}).scalar() or 0),
                    int(c.execute(text("SELECT count(*) FROM public.audit_events WHERE workspace_id = :w"), {"w": ws_id}).scalar() or 0),
                )

        before = _counts()

        invalid_values: list[tuple[str, object, tuple[str, ...]]] = [
            ("nan_str", "NaN", ("22023",)),
            ("inf_str", "Infinity", ("22023",)),
            ("neg_inf_str", "-Infinity", ("22023",)),
            ("excess_prec", "1.234", ("22023",)),
            ("sci_notation", "1e5", ("22023",)),
            ("negative", "-1.00", ("22023",)),
            ("bad_alpha", "abc", ("22023",)),
            ("out_of_range", "99999999999999999.99", ("22003", "22023")),
            ("json_bool", True, ("22023",)),
            ("json_array", [1], ("22023",)),
            ("json_object", {"v": 1}, ("22023",)),
        ]
        for idx, (label, bad_val, expected_codes) in enumerate(invalid_values):
            bad_sum = {**base_summary, "cash_and_bank": bad_val}
            with Session(app) as s:
                set_transaction_tenant_context(s, user_id=user_id, workspace_id=ws_id)
                with pytest.raises(DBAPIError) as exc:
                    s.execute(
                        text(
                            "SELECT * FROM public.record_financial_upload(:w, :s, :sha, 'bad.xlsx', '1.0.0', '1.0.0', 'accepted', CAST(:sum AS jsonb), CAST(:it AS jsonb), '[]'::jsonb)"
                        ),
                        {"w": ws_id, "s": sess_id, "sha": f"{idx:064x}", "sum": json.dumps(bad_sum), "it": json.dumps(base_items)},
                    )
                code = getattr(exc.value.orig, "sqlstate", None)
                assert code in expected_codes, f"{label}: got SQLSTATE {code}, expected {expected_codes}"
                s.rollback()

        assert _counts() == before

        # Verify invalid monetary inputs across ALL 10 summary fields + ALL 3 item fields.
        summary_money_fields = [
            "cash_and_bank", "income_fytd", "expense_fytd", "gst_payable",
            "ar_control_total", "ap_control_total", "ar_detail_total", "ap_detail_total",
            "ar_due_date_unknown_total", "ap_due_date_unknown_total",
        ]
        item_money_fields = ["pending_amount", "original_amount", "paid_amount"]
        for f_idx, field in enumerate(summary_money_fields):
            for v_idx, bad_val in enumerate(["NaN", "1.234", True]):
                bad_sum = {**base_summary, field: bad_val}
                with Session(app) as s:
                    set_transaction_tenant_context(s, user_id=user_id, workspace_id=ws_id)
                    with pytest.raises(DBAPIError) as exc:
                        s.execute(
                            text(
                                "SELECT * FROM public.record_financial_upload(:w, :s, :sha, 'f.xlsx', '1.0.0', '1.0.0', 'accepted', CAST(:sum AS jsonb), CAST(:it AS jsonb), '[]'::jsonb)"
                            ),
                            {"w": ws_id, "s": sess_id, "sha": f"1{f_idx:02d}{v_idx:061d}", "sum": json.dumps(bad_sum), "it": json.dumps(base_items)},
                        )
                    assert getattr(exc.value.orig, "sqlstate", None) == "22023", f"summary.{field}={bad_val}"
                    s.rollback()
        for f_idx, field in enumerate(item_money_fields):
            for v_idx, bad_val in enumerate(["NaN", "1.234", [1]]):
                bad_it = [{**base_items[0], field: bad_val}]
                with Session(app) as s:
                    set_transaction_tenant_context(s, user_id=user_id, workspace_id=ws_id)
                    with pytest.raises(DBAPIError) as exc:
                        s.execute(
                            text(
                                "SELECT * FROM public.record_financial_upload(:w, :s, :sha, 'i.xlsx', '1.0.0', '1.0.0', 'accepted', CAST(:sum AS jsonb), CAST(:it AS jsonb), '[]'::jsonb)"
                            ),
                            {"w": ws_id, "s": sess_id, "sha": f"2{f_idx:02d}{v_idx:061d}", "sum": json.dumps(base_summary), "it": json.dumps(bad_it)},
                        )
                    assert getattr(exc.value.orig, "sqlstate", None) == "22023", f"item.{field}={bad_val}"
                    s.rollback()

        assert _counts() == before
    finally:
        _cleanup_workspace_and_user(mig, ws_id, user_id)
        client.__exit__(None, None, None)
        app.dispose()
        mig.dispose()


@requires_pg
def test_0010_all_13_monetary_column_check_constraints_reject_nan(monkeypatch: pytest.MonkeyPatch) -> None:
    """Direct UPDATE with 'NaN'::numeric must fail SQLSTATE 23514 on all 13 monetary columns."""
    mig = create_engine(MIGRATOR_URL, future=True)
    tag = uuid4().hex[:8]
    client, ctx, _prov, headers, user_id, ws_id, _sid, _sref, _tok = _seed_authorized_context(monkeypatch, mig, tag)
    try:
        r_up = ctx.post(
            f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
            headers={**headers, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "X-Filename": "c13.xlsx"},
            content=_make_workbook_bytes(),
        )
        assert r_up.status_code == 201
        up_id = UUID(r_up.json()["upload_id"])

        for cname, col in _FU_COLS:
            with mig.connect() as c:
                with pytest.raises(DBAPIError) as exc:
                    c.execute(text(f"UPDATE public.financial_uploads SET {col} = 'NaN'::numeric WHERE id = :u"), {"u": up_id})
                assert getattr(exc.value.orig, "sqlstate", None) == "23514"
                assert cname in str(exc.value.orig) or col in str(exc.value.orig)
                c.rollback()

        for cname, col in _FSI_COLS:
            with mig.connect() as c:
                exists = c.execute(
                    text("SELECT 1 FROM pg_constraint WHERE conname = :n"),
                    {"n": cname},
                ).scalar()
                assert exists == 1, f"Missing constraint {cname}"
                with pytest.raises(DBAPIError) as exc:
                    c.execute(text(f"UPDATE public.financial_snapshot_items SET {col} = 'NaN'::numeric WHERE upload_id = :u"), {"u": up_id})
                assert getattr(exc.value.orig, "sqlstate", None) == "23514"
                assert (
                    cname in str(exc.value.orig)
                    or col in str(exc.value.orig)
                    or "ck_financial_items_arithmetic" in str(exc.value.orig)
                )
                c.rollback()
    finally:
        _cleanup_workspace_and_user(mig, ws_id, user_id)
        client.__exit__(None, None, None)
        mig.dispose()


@requires_pg
def test_0010_invalid_existing_nan_refuses_upgrade_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    """Seed 'NaN'::numeric under 0009, prove upgrade to 0010 refuses safely with 22023 and leaves DB at 0009."""
    monkeypatch.setenv("DATABASE_URL", MIGRATOR_URL or "")
    mig = create_engine(MIGRATOR_URL, future=True)
    cfg = _cfg()
    tag = uuid4().hex[:8]
    client, ctx, _prov, headers, user_id, ws_id, _sid, _sref, _tok = _seed_authorized_context(monkeypatch, mig, tag)
    try:
        r_up = ctx.post(
            f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
            headers={**headers, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "X-Filename": "nan09.xlsx"},
            content=_make_workbook_bytes(),
        )
        assert r_up.status_code == 201
        up_id = UUID(r_up.json()["upload_id"])

        # Remove valid row temporarily, downgrade to 0009, insert row & poison cash_and_bank='NaN'.
        _cleanup_workspace_and_user(mig, ws_id, user_id)
        monkeypatch.setenv("DATABASE_URL", MIGRATOR_URL or "")
        command.downgrade(cfg, "20261214_0009")

        # Insert minimal NaN row directly under 0009 (where CHECK >= 0 wrongly allowed NaN).
        client2, ctx2, _p2, hdrs2, u2, w2, _s2, _sr2, _t2 = _seed_authorized_context(monkeypatch, mig, f"n{tag}")
        try:
            r2 = ctx2.post(
                f"/api/v1/workspaces/{w2}/financial-ingestion/uploads",
                headers={**hdrs2, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "X-Filename": "nan.xlsx"},
                content=_make_workbook_bytes(),
            )
            assert r2.status_code == 201
            up2 = UUID(r2.json()["upload_id"])
            with mig.begin() as c:
                c.execute(text("UPDATE public.financial_uploads SET cash_and_bank = 'NaN'::numeric WHERE id = :u"), {"u": up2})

            monkeypatch.setenv("DATABASE_URL", MIGRATOR_URL or "")
            with pytest.raises(DBAPIError) as exc:
                command.upgrade(cfg, "20261214_0010")
            assert getattr(exc.value.orig, "sqlstate", None) == "22023"
            assert "EXISTING_NONFINITE_MONETARY_DATA" in str(exc.value.orig)

            with mig.connect() as c:
                assert c.execute(text("SELECT version_num FROM public.alembic_version")).scalar() == "20261214_0009"
        finally:
            _cleanup_workspace_and_user(mig, w2, u2)
            client2.__exit__(None, None, None)
    finally:
        monkeypatch.setenv("DATABASE_URL", MIGRATOR_URL or "")
        command.upgrade(cfg, "head")
        client.__exit__(None, None, None)
        mig.dispose()


@requires_pg
def test_di_p01_revocation_during_report_calculation(monkeypatch: pytest.MonkeyPatch) -> None:
    """DI-P01: Session valid at start of calculation; revoked on another connection mid-calc; delivery rejected 401."""
    mig = create_engine(MIGRATOR_URL, future=True)
    app = create_engine(APP_URL, future=True)
    tag = uuid4().hex[:8]
    client, ctx, _prov, headers, user_id, ws_id, sess_id, session_ref, _tok = _seed_authorized_context(monkeypatch, mig, tag)
    try:
        r_up = ctx.post(
            f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
            headers={**headers, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "X-Filename": "midcalc.xlsx"},
            content=_make_workbook_bytes(),
        )
        assert r_up.status_code == 201
        upload_id = UUID(r_up.json()["upload_id"])

        orig_compute = cfo_service.compute_cfo_intelligence
        revoked_flag = threading.Event()

        def _compute_with_mid_revocation(*args, **kwargs):
            result = orig_compute(*args, **kwargs)
            if not revoked_flag.is_set():
                # Simulate another DB connection revoking the session while report calculation is in flight.
                with mig.begin() as c:
                    c.execute(text("UPDATE public.auth_sessions SET status = 'revoked', revoked_at = now() WHERE id = :s"), {"s": sess_id})
                revoked_flag.set()
            return result

        monkeypatch.setattr(cfo_service, "compute_cfo_intelligence", _compute_with_mid_revocation)

        with Session(app) as s:
            with pytest.raises(HTTPException) as exc:
                get_cfo_intelligence(s, user_id=user_id, workspace_id=ws_id, upload_id=upload_id, session_ref=session_ref)
            assert exc.value.status_code == 401
        assert revoked_flag.is_set()

        with Session(app) as s:
            with pytest.raises(HTTPException) as exc_b:
                get_cfo_business_brief(s, user_id=user_id, workspace_id=ws_id, upload_id=upload_id, session_ref=session_ref)
            assert exc_b.value.status_code == 401
    finally:
        _cleanup_workspace_and_user(mig, ws_id, user_id)
        client.__exit__(None, None, None)
        app.dispose()
        mig.dispose()


@requires_ops
def test_pi_r01_grant_first_then_revoke_reverse_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """PI-R01 reverse serialization order: grant holds workspace lock, revoke waits, final state is revoked."""
    mig = create_engine(MIGRATOR_URL, future=True)
    ops1 = create_engine(OPS_URL, future=True)
    ops2 = create_engine(OPS_URL, future=True)
    tag = uuid4().hex[:8]
    client, _ctx, _prov, _hdrs, user_id, ws_id, _sid, _sref, _tok = _seed_authorized_context(monkeypatch, mig, tag)
    try:
        # Remove seeded trial so grant inserts a fresh entitlement cleanly.
        with mig.begin() as c:
            c.execute(text("DELETE FROM public.agent_entitlements WHERE workspace_id = :w"), {"w": ws_id})

        locked = threading.Event()
        release = threading.Event()
        errors: list[BaseException] = []

        def _tx1_grant():
            try:
                with ops1.begin() as c:
                    c.execute(
                        text(
                            "SELECT public.ops_grant_agent_entitlement(:w, 'cfo_agent', 'trial', 'ci-op-1', 'pilot_manual', now(), now() + interval '14 days', 'rev-ord-grant', false)"
                        ),
                        {"w": ws_id},
                    )
                    locked.set()
                    release.wait(timeout=5.0)
            except BaseException as exc:
                errors.append(exc)

        def _tx2_revoke():
            try:
                assert locked.wait(timeout=5.0)
                with ops2.begin() as c:
                    c.execute(
                        text("SELECT public.ops_revoke_agent_entitlement(:w, 'cfo_agent', 'ci-op-2', 'rev-ord-revoke')"),
                        {"w": ws_id},
                    )
            except BaseException as exc:
                errors.append(exc)

        t1 = threading.Thread(target=_tx1_grant)
        t2 = threading.Thread(target=_tx2_revoke)
        t1.start()
        t2.start()
        threading.Event().wait(timeout=0.15)
        release.set()
        t1.join(timeout=5.0)
        t2.join(timeout=5.0)
        assert not t1.is_alive() and not t2.is_alive()
        assert errors == []

        with mig.connect() as c:
            final_status = c.execute(
                text("SELECT status FROM public.agent_entitlements WHERE workspace_id = :w ORDER BY created_at DESC LIMIT 1"),
                {"w": ws_id},
            ).scalar()
        assert final_status == "revoked"
    finally:
        _cleanup_workspace_and_user(mig, ws_id, user_id)
        client.__exit__(None, None, None)
        ops1.dispose()
        ops2.dispose()
        mig.dispose()
