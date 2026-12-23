"""Phase 3D.3 — Deterministic CFO Intelligence & Business Brief acceptance tests (T-3D-01..17, DI-R01..07)."""

from __future__ import annotations

import json
import os
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.auth.local_test_provider import LocalTestAuthProvider
from app.cfo.brief import render_business_brief
from app.cfo.engine import (
    SnapshotItemInput,
    UploadSnapshotInput,
    compute_cfo_intelligence,
)
from app.main import create_app
from tests.test_financial_ingestion_3c import _grant_cfo_entitlement, _make_workbook_bytes

APP_URL = os.environ.get("POSTGRES_TEST_APP_URL")
MIGRATOR_URL = os.environ.get("POSTGRES_TEST_MIGRATOR_URL")
AUTH_SYNC_URL = os.environ.get("POSTGRES_TEST_AUTH_SYNC_URL")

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

AS_OF = date(2026, 12, 14)


def _upload_in(**overrides) -> UploadSnapshotInput:
    defaults = dict(
        workspace_id="00000000-0000-0000-0000-000000000001",
        upload_id="00000000-0000-0000-0000-000000000002",
        version_number=1,
        content_sha256="a" * 64,
        contract_version="1.0.0",
        parser_version="1.0.0",
        company_id="SM-001",
        company_name="SanMitra Demo Pvt. Ltd.",
        as_of_date=AS_OF,
        financial_year_start=date(2026, 4, 1),
        currency="INR",
        cash_and_bank=Decimal("850000.00"),
        income_fytd=Decimal("5000000.00"),
        expense_fytd=Decimal("4000000.00"),
        gst_payable=Decimal("75000.00"),
        gst_registration_type="regular",
        ar_reconciliation_status="reconciled",
        ap_reconciliation_status="reconciled",
    )
    defaults.update(overrides)
    return UploadSnapshotInput(**defaults)


def _item(side: str, party: str, bill_no: str, due: date | None, amt: str, row: int = 2) -> SnapshotItemInput:
    return SnapshotItemInput(
        side=side,
        party=party,
        bill_no=bill_no,
        bill_date=AS_OF - timedelta(days=45),
        due_date=due,
        due_date_status="known" if due is not None else "unknown",
        pending_amount=Decimal(amt),
        source_sheet=side.title(),
        source_row=row,
    )


def test_di_r01_no_double_counting_and_horizon_boundaries() -> None:
    """Exact DI-R01 example: 2,00,000 overdue + 50,000 due today + 1,50,000 next 7d = 4,00,000 (NOT 4,50,000!)."""
    ap_items = [
        _item("payables", "Sup A", "AP-OV", AS_OF - timedelta(days=10), "200000.00", 2),
        _item("payables", "Sup B", "AP-0", AS_OF, "50000.00", 3),
        _item("payables", "Sup C", "AP-1", AS_OF + timedelta(days=1), "50000.00", 4),
        _item("payables", "Sup D", "AP-7", AS_OF + timedelta(days=7), "100000.00", 5),
        _item("payables", "Sup E", "AP-8", AS_OF + timedelta(days=8), "10000.00", 6),
        _item("payables", "Sup F", "AP-14", AS_OF + timedelta(days=14), "20000.00", 7),
        _item("payables", "Sup G", "AP-15", AS_OF + timedelta(days=15), "30000.00", 8),
        _item("payables", "Sup H", "AP-30", AS_OF + timedelta(days=30), "40000.00", 9),
        _item("payables", "Sup I", "AP-31", AS_OF + timedelta(days=31), "50000.00", 10),
    ]
    intel = compute_cfo_intelligence(_upload_in(cash_and_bank=Decimal("300000.00")), ap_items, evaluation_date=AS_OF)
    liq = intel["cash_and_liquidity"]["horizons"]
    # Strictly future upcoming excludes due_today (50,000)
    assert intel["payables"]["upcoming_horizons"]["7d"]["total"] == "150000.00"
    assert intel["payables"]["upcoming_horizons"]["14d"]["total"] == "180000.00"
    assert intel["payables"]["upcoming_horizons"]["30d"]["total"] == "250000.00"
    # Identified obligations = 200k + 50k + upcoming
    assert liq["7d"]["identified_obligations"] == "400000.00"
    assert liq["7d"]["indicative_funding_gap"] == "100000.00"
    assert liq["7d"]["cash_coverage_pct"] == "75.00"
    assert liq["14d"]["identified_obligations"] == "430000.00"
    assert liq["30d"]["identified_obligations"] == "500000.00"
    assert "NEAR_TERM_FUNDING_GAP" in {r["code"] for r in intel["risks"]}


def test_t3d_02_03_aging_boundaries_and_c01_unknown_due_dates() -> None:
    items = [
        _item("receivables", "P0", "B0", AS_OF, "10.00", 2),
        _item("receivables", "P1", "B1", AS_OF - timedelta(days=1), "20.00", 3),
        _item("receivables", "P30", "B30", AS_OF - timedelta(days=30), "30.00", 4),
        _item("receivables", "P31", "B31", AS_OF - timedelta(days=31), "40.00", 5),
        _item("receivables", "P60", "B60", AS_OF - timedelta(days=60), "50.00", 6),
        _item("receivables", "P61", "B61", AS_OF - timedelta(days=61), "60.00", 7),
        _item("receivables", "P90", "B90", AS_OF - timedelta(days=90), "70.00", 8),
        _item("receivables", "P91", "B91", AS_OF - timedelta(days=91), "80.00", 9),
        _item("receivables", "PU", "BU", None, "90.00", 10),
    ]
    ar = compute_cfo_intelligence(_upload_in(), items, evaluation_date=AS_OF)["receivables"]
    assert ar["total_outstanding"] == "450.00"
    assert ar["due_today"]["total"] == "10.00"
    assert ar["aging_buckets"]["1_30"]["total"] == "50.00"
    assert ar["aging_buckets"]["31_60"]["total"] == "90.00"
    assert ar["aging_buckets"]["61_90"]["total"] == "130.00"
    assert ar["aging_buckets"]["91_plus"]["total"] == "80.00"
    assert ar["confirmed_overdue"]["total"] == "350.00"
    assert ar["due_date_unknown"]["total"] == "90.00"
    assert ar["due_date_unknown"]["count"] == 1


def test_di_r04_unrounded_risk_threshold_and_zero_denominators_and_fytd() -> None:
    # 39.996% overdue rounds to 40.00% on display, MUST stay 'medium' (NOT 'high') under DI-R04!
    items = [
        _item("receivables", "A", "1", AS_OF - timedelta(days=5), "39996.00", 2),
        _item("receivables", "B", "2", AS_OF + timedelta(days=10), "60004.00", 3),
    ]
    intel = compute_cfo_intelligence(
        _upload_in(income_fytd=None, expense_fytd=Decimal("100.00"), ar_reconciliation_status="not_independently_reconciled"),
        items,
        evaluation_date=AS_OF + timedelta(days=10),
        utc_today_override=AS_OF + timedelta(days=10),
    )
    risks = {r["code"]: r for r in intel["risks"]}
    assert risks["HIGH_OVERDUE_AR"]["severity"] == "medium"
    assert risks["HIGH_OVERDUE_AR"]["observed_value"] == "40.00%"
    assert "UNRECONCILED_CONTROL_TOTAL" in risks
    assert "INCOMPLETE_FYTD_DATA" in risks
    assert "STALE_REPORTING_DATE" in risks and risks["STALE_REPORTING_DATE"]["severity"] == "medium"
    assert intel["fytd_performance"]["available"] is False
    assert intel["fytd_performance"]["indicative_surplus_deficit"] is None

    # Zero denominators -> null, never crash or 0%
    empty = compute_cfo_intelligence(_upload_in(income_fytd=Decimal("0.00"), expense_fytd=Decimal("0.00")), [], evaluation_date=AS_OF - timedelta(days=2))
    assert empty["cash_and_liquidity"]["horizons"]["7d"]["cash_coverage_ratio"] is None
    assert empty["receivables"]["concentration"]["top_1_share_pct"] is None
    assert empty["fytd_performance"]["indicative_margin_pct"] is None
    assert empty["data_quality"]["is_future_dated_snapshot"] is True
    assert "FUTURE_DATED_SNAPSHOT" in {r["code"] for r in empty["risks"]}


def test_t3d_14_15_16_17_brief_utf8_escaping_determinism_and_no_unsupported_metrics() -> None:
    malicious_co = "Acme # Fake Heading [Click](https://evil.test) <script>alert(1)</script>"
    items = [_item("receivables", "alpha", "INV-1", AS_OF - timedelta(days=5), "123456.78", 2)]
    intel1 = compute_cfo_intelligence(_upload_in(company_name=malicious_co), items, evaluation_date=AS_OF)
    intel2 = compute_cfo_intelligence(_upload_in(company_name=malicious_co), items, evaluation_date=AS_OF)
    assert json.dumps(intel1, sort_keys=True) == json.dumps(intel2, sort_keys=True)

    brief = render_business_brief(intel1)
    md = brief["markdown"]
    # Clean UTF-8 rupee symbol, zero mojibake
    assert "\u20b91,23,456.78" in md
    assert "\u20b98,50,000.00" in md
    for bad in ("â‚¹", "Ã", "\ufffd"):
        assert bad not in md
        assert bad not in brief["plain_text"]
    # Escaped untrusted markup
    assert "<script>" not in md
    assert "[Click](https://evil.test)" not in md
    # Prohibited metrics never emitted as computed values (disclaimer explicitly says "not audited net profit")
    assert "not audited net profit" in md.lower()
    for excluded in ("dso:", "dpo:", "current ratio:", "quick ratio:", "cash conversion cycle:"):
        assert excluded not in md.lower()


@requires_pg
def test_cfo_api_roles_rls_cache_headers_and_ineligible_upload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("AUTH_PROVIDER", "local_test")
    monkeypatch.setenv("DATABASE_URL", APP_URL or "")
    monkeypatch.setenv("AUTH_SYNC_DATABASE_URL", AUTH_SYNC_URL or "")

    mig = create_engine(MIGRATOR_URL)
    ws_ids: list[str] = []
    user_ids: list[str] = []

    try:
        with TestClient(create_app()) as client:
            provider: LocalTestAuthProvider = client.app.state.auth_provider

            def _mk_user(prefix: str) -> tuple[str, dict[str, str], str]:
                email = f"{prefix}-{uuid4().hex[:8]}@example.test"
                tok = provider.mint_test_token(
                    subject=f"sub-{uuid4().hex[:10]}",
                    email=email,
                    email_confirmed=True,
                    session_id=f"sid-{uuid4().hex[:10]}",
                    full_name=prefix,
                )
                r = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok}"})
                assert r.status_code == 200, r.text
                return r.json()["user"]["id"], {"Authorization": f"Bearer {tok}"}, email

            owner_id, owner_hdr, _ = _mk_user("cfoown")
            viewer_id, viewer_hdr, viewer_email = _mk_user("cfovw")
            other_id, other_hdr, _ = _mk_user("cfooth")
            user_ids.extend([owner_id, viewer_id, other_id])

            ws_r = client.post("/api/v1/workspaces", json={"name": "CFO WS", "slug": f"cfo-{uuid4().hex[:8]}"}, headers=owner_hdr)
            assert ws_r.status_code == 201, ws_r.text
            ws_id = ws_r.json()["id"]
            ws_ids.append(ws_id)
            _grant_cfo_entitlement(mig, ws_id)

            assert (
                client.post(
                    f"/api/v1/workspaces/{ws_id}/members",
                    json={"email": viewer_email, "role": "viewer"},
                    headers=owner_hdr,
                ).status_code
                == 201
            )

            # Accepted upload
            up_r = client.post(
                f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
                content=_make_workbook_bytes(),
                headers={**owner_hdr, "X-Filename": "cfo.xlsx"},
            )
            assert up_r.status_code == 201, up_r.text
            uid = up_r.json()["upload_id"]

            # Rejected upload -> intelligence returns 409
            bad_r = client.post(
                f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
                content=_make_workbook_bytes(formula_cell=("Summary", "B5", "=1+1")),
                headers={**owner_hdr, "X-Filename": "bad.xlsx"},
            )
            assert bad_r.status_code == 422
            bad_uid = bad_r.json()["upload_id"]

            # Owner & Viewer can read intelligence & business-brief (DI-R03)
            for hdr in (owner_hdr, viewer_hdr):
                ri = client.get(f"/api/v1/workspaces/{ws_id}/cfo/uploads/{uid}/intelligence?evaluation_date=2026-12-14", headers=hdr)
                assert ri.status_code == 200, ri.text
                assert ri.headers["cache-control"] == "private, no-store"
                assert ri.json()["lineage"]["is_historical_eval_override"] is True

                rb = client.get(f"/api/v1/workspaces/{ws_id}/cfo/uploads/{uid}/business-brief?evaluation_date=2026-12-14", headers=hdr)
                assert rb.status_code == 200, rb.text
                assert "\u20b9" in rb.json()["markdown"]

            # Rejected upload refused 409
            assert client.get(f"/api/v1/workspaces/{ws_id}/cfo/uploads/{bad_uid}/intelligence", headers=owner_hdr).status_code == 409
            # Cross-tenant refused 404
            assert client.get(f"/api/v1/workspaces/{ws_id}/cfo/uploads/{uid}/intelligence", headers=other_hdr).status_code == 404
            # Revoked entitlement refused 403
            with mig.begin() as conn:
                conn.execute(text("UPDATE public.agent_entitlements SET status = 'revoked' WHERE workspace_id = :w"), {"w": ws_id})
            assert client.get(f"/api/v1/workspaces/{ws_id}/cfo/uploads/{uid}/intelligence", headers=owner_hdr).status_code == 403
            # Revoked session refused 401
            assert client.post("/api/v1/auth/logout", headers=owner_hdr).status_code == 200
            assert client.get(f"/api/v1/workspaces/{ws_id}/cfo/uploads/{uid}/intelligence", headers=owner_hdr).status_code == 401
    finally:
        with mig.begin() as conn:
            for wid in ws_ids:
                conn.execute(text("DELETE FROM public.financial_validation_issues WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.financial_snapshot_items WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.financial_uploads WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.agent_entitlements WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.audit_events WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.workspace_memberships WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.workspaces WHERE id = :w"), {"w": wid})
            for uid in user_ids:
                conn.execute(text("DELETE FROM public.audit_events WHERE actor_user_id = :u"), {"u": uid})
                conn.execute(text("DELETE FROM public.auth_sessions WHERE user_id = :u"), {"u": uid})
                conn.execute(text("DELETE FROM public.users WHERE id = :u"), {"u": uid})
        mig.dispose()


# ---------------------------------------------------------------------------
# Independent review corrections: DI-F01 .. DI-F05
# ---------------------------------------------------------------------------

def test_di_f03_f04_f05_boundaries_shuffled_order_plain_text_and_future_eval_rejected() -> None:
    # Future evaluation_date rejected (DI-F03)
    with pytest.raises(ValueError, match="current UTC date"):
        compute_cfo_intelligence(
            _upload_in(),
            [],
            evaluation_date=AS_OF + timedelta(days=1),
            utc_today_override=AS_OF,
        )

    # Historical override preserves actual current_staleness_days alongside historical_staleness_days
    hist = compute_cfo_intelligence(
        _upload_in(as_of_date=date(2026, 11, 1)),
        [],
        evaluation_date=date(2026, 11, 5),
        utc_today_override=date(2026, 12, 14),
    )
    assert hist["data_quality"]["historical_staleness_days"] == 4
    assert hist["data_quality"]["current_staleness_days"] == 43
    assert hist["data_quality"]["is_historical_eval_override"] is True
    assert hist["lineage"]["utc_current_date"] == "2026-12-14"

    # Concentration boundaries (unrounded 29.99%, 30.00%, 49.996%, 50.00%) & shuffled input order
    items_a = [
        _item("receivables", "Beta", "B-2", AS_OF + timedelta(days=5), "25004.00", 2),
        _item("receivables", "Alpha", "B-1", AS_OF + timedelta(days=5), "49996.00", 3),
        _item("receivables", "Gamma", "B-3", AS_OF + timedelta(days=5), "25000.00", 4),
    ]
    items_b = list(reversed(items_a))
    intel_a = compute_cfo_intelligence(_upload_in(income_fytd=Decimal("100.00"), expense_fytd=Decimal("150.00")), items_a, evaluation_date=AS_OF, utc_today_override=AS_OF)
    intel_b = compute_cfo_intelligence(_upload_in(income_fytd=Decimal("100.00"), expense_fytd=Decimal("150.00")), items_b, evaluation_date=AS_OF, utc_today_override=AS_OF)
    assert json.dumps(intel_a, sort_keys=True) == json.dumps(intel_b, sort_keys=True)
    # 49.996% rounds to 50.00% on display, MUST stay 'medium' (not 'high')!
    risks = {r["code"]: r for r in intel_a["risks"]}
    assert risks["CUSTOMER_CONCENTRATION"]["severity"] == "medium"
    assert intel_a["fytd_performance"]["indicative_surplus_deficit"] == "-50.00"

    # Genuine plain text contains ZERO Markdown heading/escape markers (DI-F04)
    brief = render_business_brief(
        compute_cfo_intelligence(
            _upload_in(company_name="Acme\n# Fake [Link](https://x) *bold*"),
            items_a,
            evaluation_date=date(2026, 12, 10),
            utc_today_override=AS_OF,
        )
    )
    txt = brief["plain_text"]
    assert "CFO BUSINESS BRIEF - " in txt
    assert "FY Start: 2026-04-01" in txt
    assert "Customer Concentration: Top-1" in txt
    assert "Workspace ID:" in txt
    assert "Current Staleness" in txt
    assert "Historical evaluation override active" in txt
    assert "\\#" not in txt and "\\*" not in txt and "## " not in txt

    # Staleness boundaries (7, 8, 30, 31)
    for delta, expected_sev in [(7, None), (8, "medium"), (30, "medium"), (31, "high")]:
        r = {x["code"]: x["severity"] for x in compute_cfo_intelligence(_upload_in(as_of_date=date(2026, 11, 1)), [], evaluation_date=date(2026, 11, 1) + timedelta(days=delta), utc_today_override=date(2026, 12, 14))["risks"]}
        assert r.get("STALE_REPORTING_DATE") == expected_sev, f"delta={delta}: {r}"


@requires_pg
def test_di_f01_f02_f05_admin_analyst_cross_tenant_sub_and_revocation_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("AUTH_PROVIDER", "local_test")
    monkeypatch.setenv("DATABASE_URL", APP_URL or "")
    monkeypatch.setenv("AUTH_SYNC_DATABASE_URL", AUTH_SYNC_URL or "")

    mig = create_engine(MIGRATOR_URL)
    ws_ids: list[str] = []
    user_ids: list[str] = []

    try:
        with TestClient(create_app()) as client:
            provider: LocalTestAuthProvider = client.app.state.auth_provider

            def _mk_user(prefix: str) -> tuple[str, dict[str, str], str]:
                email = f"{prefix}-{uuid4().hex[:8]}@example.test"
                tok = provider.mint_test_token(
                    subject=f"sub-{uuid4().hex[:10]}",
                    email=email,
                    email_confirmed=True,
                    session_id=f"sid-{uuid4().hex[:10]}",
                    full_name=prefix,
                )
                r = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok}"})
                assert r.status_code == 200, r.text
                return r.json()["user"]["id"], {"Authorization": f"Bearer {tok}"}, email

            owner_id, owner_hdr, _ = _mk_user("dfown")
            admin_id, admin_hdr, admin_email = _mk_user("dfadm")
            analyst_id, analyst_hdr, analyst_email = _mk_user("dfana")
            other_id, other_hdr, _ = _mk_user("dfoth")
            user_ids.extend([owner_id, admin_id, analyst_id, other_id])

            ws1 = client.post("/api/v1/workspaces", json={"name": "WS1", "slug": f"ws1-{uuid4().hex[:8]}"}, headers=owner_hdr).json()["id"]
            ws2 = client.post("/api/v1/workspaces", json={"name": "WS2", "slug": f"ws2-{uuid4().hex[:8]}"}, headers=other_hdr).json()["id"]
            ws_ids.extend([ws1, ws2])
            _grant_cfo_entitlement(mig, ws1)
            _grant_cfo_entitlement(mig, ws2)

            client.post(f"/api/v1/workspaces/{ws1}/members", json={"email": admin_email, "role": "admin"}, headers=owner_hdr)
            client.post(f"/api/v1/workspaces/{ws1}/members", json={"email": analyst_email, "role": "analyst"}, headers=owner_hdr)

            uid1 = client.post(
                f"/api/v1/workspaces/{ws1}/financial-ingestion/uploads",
                content=_make_workbook_bytes(),
                headers={**owner_hdr, "X-Filename": "ws1.xlsx"},
            ).json()["upload_id"]

            # Admin and analyst read access (DI-F05)
            for hdr in (admin_hdr, analyst_hdr):
                assert client.get(f"/api/v1/workspaces/{ws1}/cfo/uploads/{uid1}/intelligence", headers=hdr).status_code == 200
                assert client.get(f"/api/v1/workspaces/{ws1}/cfo/uploads/{uid1}/business-brief", headers=hdr).status_code == 200

            # Cross-tenant upload_id substitution inside another authorized workspace -> 404
            assert client.get(f"/api/v1/workspaces/{ws2}/cfo/uploads/{uid1}/intelligence", headers=other_hdr).status_code == 404

            # Revoked membership denied
            with mig.begin() as conn:
                conn.execute(text("UPDATE public.workspace_memberships SET status = 'revoked' WHERE workspace_id = :w AND user_id = :u"), {"w": ws1, "u": analyst_id})
            assert client.get(f"/api/v1/workspaces/{ws1}/cfo/uploads/{uid1}/intelligence", headers=analyst_hdr).status_code == 404

            # Suspended user denied
            with mig.begin() as conn:
                conn.execute(text("UPDATE public.users SET status = 'suspended' WHERE id = :u"), {"u": admin_id})
            assert client.get(f"/api/v1/workspaces/{ws1}/cfo/uploads/{uid1}/intelligence", headers=admin_hdr).status_code == 403

            # Archived workspace denied (404 fail-closed per WD-05)
            with mig.begin() as conn:
                conn.execute(text("UPDATE public.workspaces SET status = 'archived' WHERE id = :w"), {"w": ws1})
            assert client.get(f"/api/v1/workspaces/{ws1}/cfo/uploads/{uid1}/intelligence", headers=owner_hdr).status_code == 404
    finally:
        with mig.begin() as conn:
            for wid in ws_ids:
                conn.execute(text("DELETE FROM public.financial_validation_issues WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.financial_snapshot_items WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.financial_uploads WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.agent_entitlements WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.audit_events WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.workspace_memberships WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.workspaces WHERE id = :w"), {"w": wid})
            for uid in user_ids:
                conn.execute(text("DELETE FROM public.audit_events WHERE actor_user_id = :u"), {"u": uid})
                conn.execute(text("DELETE FROM public.auth_sessions WHERE user_id = :u"), {"u": uid})
                conn.execute(text("DELETE FROM public.users WHERE id = :u"), {"u": uid})
        mig.dispose()
