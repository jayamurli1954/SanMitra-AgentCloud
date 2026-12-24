"""Phase 3C.3 — Secure Financial Ingestion acceptance tests (unit, malicious XLSX, API, PG16 RLS, audit, migration)."""

from __future__ import annotations

import io
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.auth.local_test_provider import LocalTestAuthProvider
from app.core.config import get_settings
from app.ingestion.parser import parse_financial_workbook
from app.ingestion.template import build_values_only_template
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]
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


def _make_workbook_bytes(
    *,
    summary_rows: list[list] | None = None,
    ar_rows: list[list] | None = None,
    ap_rows: list[list] | None = None,
    headers: list[str] | None = None,
    formula_cell: tuple[str, str, str] | None = None,
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    if summary_rows is None:
        summary_rows = [
            ["Company ID", "SM-3C-001"],
            ["Company Name", "SanMitra Test Co Pvt. Ltd."],
            ["As of date", "2026-12-10"],
            ["Currency", "INR"],
            ["Cash and bank balance", "150000.00"],
            ["Income FYTD", "800000.00"],
            ["Expense FYTD", "500000.00"],
            ["Receivables control total", "30000.00"],
            ["Payables control total", "12000.00"],
        ]
    for r in summary_rows:
        ws.append(r)

    hdr = headers or ["Party", "Bill no", "Bill date", "Due date", "Pending amount", "Original amount", "Paid amount", "Transaction type"]
    ar = wb.create_sheet("Receivables")
    ar.append(hdr)
    for r in (
        ar_rows
        if ar_rows is not None
        else [
            ["Alpha Retail", "AR-001", "2026-11-01", "2026-12-01", "20000.00", "25000.00", "5000.00", "Invoice"],
            ["Beta Traders", "AR-002", "2026-11-15", None, "10000.00", "10000.00", "0.00", "Invoice"],
        ]
    ):
        ar.append(r)

    ap = wb.create_sheet("Payables")
    ap.append(hdr)
    for r in (
        ap_rows
        if ap_rows is not None
        else [
            ["Gamma Supply", "AP-001", "2026-11-10", "2026-12-20", "12000.00", "12000.00", "0.00", "Bill"],
        ]
    ):
        ap.append(r)

    if formula_cell is not None:
        sheet_name, coord, expr = formula_cell
        wb[sheet_name][coord] = expr

    buf = io.BytesIO()
    try:
        wb.save(buf)
        return buf.getvalue()
    finally:
        wb.close()


def _repack_zip(base_xlsx: bytes, *, extra_members: dict[str, bytes] | None = None, duplicate_member: str | None = None, mutate_member: dict[str, bytes] | None = None) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base_xlsx), "r") as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if mutate_member and info.filename in mutate_member:
                data = mutate_member[info.filename]
            zout.writestr(info.filename, data)
            if duplicate_member and info.filename == duplicate_member:
                zout.writestr(info.filename, data)
        if extra_members:
            for name, payload in extra_members.items():
                zout.writestr(name, payload)
    return out.getvalue()


def _issue_codes(res) -> set[str]:
    return {i.code for i in res.issues}


# ---------------------------------------------------------------------------
# 1. Pure financial validation & malicious XLSX security tests
# ---------------------------------------------------------------------------

def test_valid_workbook_c01_c02_and_template_passes_security() -> None:
    tmpl = build_values_only_template()
    tmpl_res = parse_financial_workbook(tmpl, filename="template.xlsx")
    assert tmpl_res.status == "accepted", tmpl_res.issues
    assert tmpl_res.summary["ar_reconciliation_status"] == "not_independently_reconciled"
    assert tmpl_res.summary["ap_reconciliation_status"] == "not_independently_reconciled"
    assert "CONTROL_TOTAL_UNAVAILABLE" in _issue_codes(tmpl_res)

    raw = _make_workbook_bytes()
    res = parse_financial_workbook(raw, filename="snapshot.xlsx")
    assert res.status == "accepted", res.issues
    assert res.summary["currency"] == "INR"
    assert res.summary["ar_reconciliation_status"] == "reconciled"
    assert res.summary["ap_reconciliation_status"] == "reconciled"
    # C-01: missing due date separately counted & valued
    assert res.summary["ar_due_date_unknown_count"] == 1
    assert res.summary["ar_due_date_unknown_total"] == "10000.00"
    assert "DUE_DATE_UNKNOWN" in _issue_codes(res)
    unknown_items = [x for x in res.items if x["bill_no"] == "AR-002"]
    assert unknown_items[0]["due_date"] is None
    assert unknown_items[0]["due_date_status"] == "unknown"


def test_c02_mismatch_and_c03_credit_notes_advances_rejected() -> None:
    # Control total mismatch blocks report eligibility
    mismatch = _make_workbook_bytes(
        summary_rows=[
            ["Company ID", "C1"],
            ["Company Name", "Mismatch Co"],
            ["As of date", "2026-12-10"],
            ["Currency", "INR"],
            ["Cash and bank balance", "1000.00"],
            ["Receivables control total", "99999.00"],
        ]
    )
    res_mm = parse_financial_workbook(mismatch, filename="mm.xlsx")
    assert res_mm.status == "rejected"
    assert res_mm.summary["ar_reconciliation_status"] == "reconciliation_failed"
    assert "CONTROL_TOTAL_MISMATCH" in _issue_codes(res_mm)

    # Negative open balance rejected non-judgmentally
    neg = _make_workbook_bytes(
        ar_rows=[["Alpha", "CN-1", "2026-11-01", "2026-12-01", "-500.00", None, None, "Invoice"]]
    )
    res_neg = parse_financial_workbook(neg, filename="neg.xlsx")
    assert res_neg.status == "rejected"
    assert "UNSUPPORTED_NEGATIVE_BALANCE" in _issue_codes(res_neg)
    neg_msg = next(i.message for i in res_neg.issues if i.code == "UNSUPPORTED_NEGATIVE_BALANCE")
    assert "legitimate" in neg_msg.lower()

    # Positive amount with unsupported Transaction type rejected
    adv = _make_workbook_bytes(
        ar_rows=[["Alpha", "ADV-1", "2026-11-01", "2026-12-01", "500.00", "500.00", "0.00", "Customer Advance"]]
    )
    res_adv = parse_financial_workbook(adv, filename="adv.xlsx")
    assert res_adv.status == "rejected"
    assert "UNSUPPORTED_TRANSACTION_TYPE" in _issue_codes(res_adv)

    # Negative cash/bank overdraft rejected
    od = _make_workbook_bytes(
        summary_rows=[
            ["Company ID", "C1"],
            ["Company Name", "OD Co"],
            ["As of date", "2026-12-10"],
            ["Currency", "INR"],
            ["Cash and bank balance", "-100.00"],
        ]
    )
    res_od = parse_financial_workbook(od, filename="od.xlsx")
    assert res_od.status == "rejected"
    assert "UNSUPPORTED_OVERDRAFT_BALANCE" in _issue_codes(res_od)


def test_c04_malicious_and_malformed_workbooks_rejected() -> None:
    base = _make_workbook_bytes()

    assert "EMPTY_FILE" in _issue_codes(parse_financial_workbook(b"", filename="a.xlsx"))
    assert "UNSUPPORTED_FILE_FORMAT" in _issue_codes(parse_financial_workbook(base, filename="evil.xlsm"))
    assert "INVALID_FILE_SIGNATURE" in _issue_codes(parse_financial_workbook(b"not a zip", filename="a.xlsx"))
    assert "UNSUPPORTED_ENCRYPTED_OR_LEGACY_FORMAT" in _issue_codes(
        parse_financial_workbook(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32, filename="a.xlsx")
    )

    # Path traversal
    trav = _repack_zip(base, extra_members={"../evil.xml": b"<x/>"})
    assert "UNSAFE_ARCHIVE_PATH" in _issue_codes(parse_financial_workbook(trav, filename="t.xlsx"))

    # Duplicate archive member
    dup = _repack_zip(base, duplicate_member="xl/workbook.xml")
    assert "DUPLICATE_ARCHIVE_MEMBER" in _issue_codes(parse_financial_workbook(dup, filename="d.xlsx"))

    # Macro payload
    macro = _repack_zip(base, extra_members={"xl/vbaProject.bin": b"fake"})
    assert "UNSUPPORTED_WORKBOOK_CONTENT" in _issue_codes(parse_financial_workbook(macro, filename="m.xlsx"))

    # External relationship
    ext_rels = _repack_zip(
        base,
        extra_members={
            "xl/_rels/external.rels": (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                b'<Relationship Id="rId1" Type="external" Target="https://evil.example/x.xlsx" TargetMode="External"/>'
                b"</Relationships>"
            )
        },
    )
    assert "EXTERNAL_LINK_DETECTED" in _issue_codes(parse_financial_workbook(ext_rels, filename="e.xlsx"))

    # XML entity / DTD bomb
    xxe = _repack_zip(
        base,
        mutate_member={
            "xl/workbook.xml": (
                b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
                b"<workbook>&xxe;</workbook>"
            )
        },
    )
    assert "UNSAFE_OR_MALFORMED_XML" in _issue_codes(parse_financial_workbook(xxe, filename="x.xlsx"))

    # Formula rejection (including cached-value formula!)
    formula_wb = _make_workbook_bytes(formula_cell=("Summary", "B5", "=1000+500"))
    assert "FORMULAS_NOT_ALLOWED" in _issue_codes(parse_financial_workbook(formula_wb, filename="f.xlsx"))

    # Currency conflict
    usd = _make_workbook_bytes(
        summary_rows=[
            ["Company ID", "C1"],
            ["Company Name", "USD Co"],
            ["As of date", "2026-12-10"],
            ["Currency", "USD"],
            ["Cash and bank balance", "100.00"],
        ]
    )
    assert "UNSUPPORTED_CURRENCY" in _issue_codes(parse_financial_workbook(usd, filename="u.xlsx"))

    # Row limit exceeded (5,001 rows — never silently truncated)
    big_ar = [[f"P{i}", f"B{i}", "2026-11-01", "2026-12-01", "1.00", "1.00", "0.00", "Invoice"] for i in range(5001)]
    big_wb = _make_workbook_bytes(ar_rows=big_ar)
    assert "ROW_LIMIT_EXCEEDED" in _issue_codes(parse_financial_workbook(big_wb, filename="big.xlsx"))

    # Wall-clock timeout enforcement
    timeout_res = parse_financial_workbook(base, filename="to.xlsx", timeout_seconds=-1.0)
    assert "PARSE_TIMEOUT" in _issue_codes(timeout_res)


# ---------------------------------------------------------------------------
# 2. Real-PG16 + API + RBAC + FORCE RLS + audit rollback + migration tests
# ---------------------------------------------------------------------------

def _make_client_and_env(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("AUTH_PROVIDER", "local_test")
    monkeypatch.setenv("DATABASE_URL", APP_URL or "")
    monkeypatch.setenv("AUTH_SYNC_DATABASE_URL", AUTH_SYNC_URL or "")
    app = create_app()
    return TestClient(app)


def _grant_cfo_entitlement(migrator_engine, ws_id: str) -> None:
    with Session(migrator_engine) as s:
        agent_id = s.execute(text("SELECT id FROM public.agent_catalogue WHERE agent_key = 'cfo_agent'")).scalar()
        s.execute(
            text(
                """
                INSERT INTO public.agent_entitlements (
                    workspace_id, agent_id, status, grant_source, valid_from, granted_by_actor
                ) VALUES (:wid, :aid, 'trial', 'pilot_manual', now() - interval '1 hour', 'test-fixture')
                ON CONFLICT DO NOTHING
                """
            ),
            {"wid": ws_id, "aid": agent_id},
        )
        s.commit()


def _create_user_and_session(client: TestClient, provider: LocalTestAuthProvider, email: str) -> tuple[str, dict[str, str]]:
    tok = provider.mint_test_token(
        subject=f"sub-{uuid4().hex[:12]}",
        email=email,
        email_confirmed=True,
        session_id=f"sid-{uuid4().hex[:12]}",
        full_name="Test User",
    )
    headers = {"Authorization": f"Bearer {tok}"}
    r = client.post("/api/v1/auth/session", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["user"]["id"], headers


@requires_pg
def test_api_upload_idempotency_rbac_rls_and_audit_rollback(monkeypatch: pytest.MonkeyPatch) -> None:
    mig = create_engine(MIGRATOR_URL)
    app_eng = create_engine(APP_URL)
    created_ws_ids: list[str] = []
    created_user_ids: list[str] = []

    try:
        with _make_client_and_env(monkeypatch) as client:
            provider: LocalTestAuthProvider = client.app.state.auth_provider
            owner_id, owner_hdr = _create_user_and_session(client, provider, f"owner-{uuid4().hex[:8]}@example.test")
            viewer_id, viewer_hdr = _create_user_and_session(client, provider, f"viewer-{uuid4().hex[:8]}@example.test")
            other_id, other_hdr = _create_user_and_session(client, provider, f"other-{uuid4().hex[:8]}@example.test")
            created_user_ids.extend([owner_id, viewer_id, other_id])

            ws_r = client.post("/api/v1/workspaces", json={"name": "Ingest WS", "slug": f"ing-{uuid4().hex[:8]}"}, headers=owner_hdr)
            assert ws_r.status_code == 201, ws_r.text
            ws_id = ws_r.json()["id"]
            created_ws_ids.append(ws_id)

            # Non-entitled workspace denied 403
            wb_bytes = _make_workbook_bytes()
            r_no_ent = client.post(
                f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
                content=wb_bytes,
                headers={**owner_hdr, "X-Filename": "snap.xlsx"},
            )
            assert r_no_ent.status_code == 403

            # Grant cfo_agent entitlement
            _grant_cfo_entitlement(mig, ws_id)

            # Add viewer
            mv = client.post(
                f"/api/v1/workspaces/{ws_id}/members",
                json={"email": client.get("/api/v1/auth/me", headers=viewer_hdr).json()["email"], "role": "viewer"},
                headers=owner_hdr,
            )
            assert mv.status_code == 201, mv.text

            # Viewer upload denied 403
            r_viewer = client.post(
                f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
                content=wb_bytes,
                headers={**viewer_hdr, "X-Filename": "snap.xlsx"},
            )
            assert r_viewer.status_code == 403

            # Template download succeeds for owner
            r_tmpl = client.get(f"/api/v1/workspaces/{ws_id}/financial-ingestion/template", headers=owner_hdr)
            assert r_tmpl.status_code == 200
            assert r_tmpl.content.startswith(b"PK\x03\x04")

            # First accepted upload -> 201
            r1 = client.post(
                f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
                content=wb_bytes,
                headers={**owner_hdr, "X-Filename": "../path/snap.xlsx"},
            )
            assert r1.status_code == 201, r1.text
            body1 = r1.json()
            assert body1["status"] == "accepted"
            assert body1["report_eligible"] is True
            assert body1["is_duplicate"] is False
            assert body1["raw_file_retained"] is False
            assert body1["sanitized_filename"] == "snap.xlsx"
            assert body1["ingestion_engine_available"] is True
            assert body1["cfo_execution_engine_available"] is False
            uid1 = body1["upload_id"]

            # Identical retry -> 200, idempotent
            r2 = client.post(
                f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
                content=wb_bytes,
                headers={**owner_hdr, "X-Filename": "snap.xlsx"},
            )
            assert r2.status_code == 200, r2.text
            assert r2.json()["upload_id"] == uid1
            assert r2.json()["is_duplicate"] is True

            # Cross-tenant read denied 404
            r_cross = client.get(f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads/{uid1}", headers=other_hdr)
            assert r_cross.status_code == 404

            # Items retrieval with side filter
            r_items = client.get(
                f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads/{uid1}/items?side=receivables",
                headers=owner_hdr,
            )
            assert r_items.status_code == 200
            assert r_items.json()["total"] == 2

            # Invalid upload -> 422 persisted as rejected, retryable later
            bad_wb = _make_workbook_bytes(formula_cell=("Summary", "B5", "=1+1"))
            r_bad = client.post(
                f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
                content=bad_wb,
                headers={**owner_hdr, "X-Filename": "bad.xlsx"},
            )
            assert r_bad.status_code == 422
            assert r_bad.json()["status"] == "rejected"

            # Direct SQL INSERT by agentcloud_app rejected
            with pytest.raises((ProgrammingError, DBAPIError)):
                with Session(app_eng) as s:
                    s.execute(
                        text(
                            "INSERT INTO public.financial_uploads "
                            "(workspace_id, uploaded_by_user_id, version_number, content_sha256, "
                            "sanitized_filename, contract_version, parser_version, status, "
                            "ar_reconciliation_status, ap_reconciliation_status) "
                            "VALUES (:w, :u, 99, repeat('a', 64), 'x.xlsx', '1.0.0', '1.0.0', 'rejected', 'not_evaluated', 'not_evaluated')"
                        ),
                        {"w": ws_id, "u": owner_id},
                    )
                    s.commit()

            # Fabricated financial.* audit insert rejected by RLS
            with pytest.raises((ProgrammingError, DBAPIError)):
                with Session(app_eng) as s:
                    s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": owner_id})
                    s.execute(text("SELECT set_config('app.current_workspace_id', :w, true)"), {"w": ws_id})
                    s.execute(
                        text(
                            "INSERT INTO public.audit_events "
                            "(workspace_id, actor_user_id, actor_type, event_type, target_type, target_id, outcome, metadata_sanitized) "
                            "VALUES (:w, :u, 'user', 'financial.upload.accepted', 'financial_upload', :tid, 'success', '{}'::jsonb)"
                        ),
                        {"w": ws_id, "u": owner_id, "tid": str(uuid4())},
                    )
                    s.commit()

            # Mandatory audit failure rollback test (real PG16 trigger raising 53300)
            with mig.begin() as conn:
                conn.execute(
                    text(
                        """
                        CREATE OR REPLACE FUNCTION public._tmp_fail_fin_audit() RETURNS trigger LANGUAGE plpgsql AS $$
                        BEGIN
                            IF NEW.event_type LIKE 'financial.%' THEN
                                RAISE EXCEPTION USING ERRCODE = '53300', MESSAGE = 'SIMULATED_AUDIT_DOWN';
                            END IF;
                            RETURN NEW;
                        END $$;
                        CREATE TRIGGER _tmp_trg_fail_fin_audit
                        BEFORE INSERT ON public.audit_events
                        FOR EACH ROW EXECUTE FUNCTION public._tmp_fail_fin_audit();
                        """
                    )
                )
            try:
                wb_v2 = _make_workbook_bytes(
                    summary_rows=[
                        ["Company ID", "SM-3C-002"],
                        ["Company Name", "Rollback Test Co"],
                        ["As of date", "2026-12-10"],
                        ["Currency", "INR"],
                        ["Cash and bank balance", "900.00"],
                        ["Receivables control total", "30000.00"],
                        ["Payables control total", "12000.00"],
                    ]
                )
                r_fail = client.post(
                    f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
                    content=wb_v2,
                    headers={**owner_hdr, "X-Filename": "rollback.xlsx"},
                )
                assert r_fail.status_code == 503
                with mig.connect() as conn:
                    cnt = conn.execute(
                        text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :w AND company_id = 'SM-3C-002'"),
                        {"w": ws_id},
                    ).scalar()
                    assert cnt == 0
            finally:
                with mig.begin() as conn:
                    conn.execute(text("DROP TRIGGER IF EXISTS _tmp_trg_fail_fin_audit ON public.audit_events"))
                    conn.execute(text("DROP FUNCTION IF EXISTS public._tmp_fail_fin_audit()"))

            # Revoked session denied 401
            assert client.post("/api/v1/auth/logout", headers=owner_hdr).status_code == 200
            r_rev = client.get(f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads", headers=owner_hdr)
            assert r_rev.status_code == 401
    finally:
        with mig.begin() as conn:
            for wid in created_ws_ids:
                conn.execute(text("DELETE FROM public.financial_validation_issues WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.financial_snapshot_items WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.financial_uploads WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.agent_entitlements WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.audit_events WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.workspace_memberships WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.workspaces WHERE id = :w"), {"w": wid})
            for uid in created_user_ids:
                conn.execute(text("DELETE FROM public.audit_events WHERE actor_user_id = :u"), {"u": uid})
                conn.execute(text("DELETE FROM public.auth_sessions WHERE user_id = :u"), {"u": uid})
                conn.execute(text("DELETE FROM public.users WHERE id = :u"), {"u": uid})
        mig.dispose()
        app_eng.dispose()


@requires_pg
def test_migration_0009_force_rls_and_downgrade_guard() -> None:
    mig = create_engine(MIGRATOR_URL)
    prev_db_url = os.environ.get("DATABASE_URL")
    cfg = Config()
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    try:
        with mig.connect() as conn:
            force_rls = conn.execute(
                text(
                    "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                    "WHERE n.nspname='public' AND c.relforcerowsecurity"
                )
            ).scalar()
            assert force_rls == 13

        os.environ["DATABASE_URL"] = MIGRATOR_URL
        command.downgrade(cfg, "20261214_0008")
        with mig.connect() as conn:
            force_rls_0008 = conn.execute(
                text(
                    "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                    "WHERE n.nspname='public' AND c.relforcerowsecurity"
                )
            ).scalar()
            assert force_rls_0008 == 6
    finally:
        os.environ["DATABASE_URL"] = MIGRATOR_URL
        command.upgrade(cfg, "head")
        if prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db_url
        mig.dispose()


# ---------------------------------------------------------------------------
# 3. Independent review corrections: FI-R01 .. FI-R10
# ---------------------------------------------------------------------------

def test_fi_r01_r02_r03_r04_r08_r09_strict_financial_validation() -> None:
    # Indian & international grouping accepted, leading zeros preserved, default FY disclosed
    ok_wb = _make_workbook_bytes(
        summary_rows=[
            ["Company ID", "00123"],
            ["Company Name", "Grouping Test Pvt. Ltd."],
            ["As of date", "2026-12-10"],
            ["Currency", "INR"],
            ["Cash and bank balance", "₹1,00,000.00"],
            ["Receivables control total", "100,000.00"],
        ],
        ar_rows=[
            ["Alpha", "INV-1", "2026-11-01", "2026-12-01", "1,00,000.00", "100,000.00", "0.00", "Sales Invoice"],
        ],
        ap_rows=[],
    )
    ok_res = parse_financial_workbook(ok_wb, filename="ok.xlsx")
    assert ok_res.status == "accepted", ok_res.issues
    assert ok_res.summary["company_id"] == "00123"
    assert ok_res.summary["cash_and_bank"] == "100000.00"
    assert ok_res.summary["ar_detail_total"] == "100000.00"
    assert "DEFAULT_FY_START_APPLIED" in _issue_codes(ok_res)

    # Malformed grouping, extreme exponent, NaN/Infinity, conflicting signs
    for bad_amt, expected_codes in [
        ("1,2,3.00", {"INVALID_AMOUNT"}),
        ("1E1000", {"INVALID_AMOUNT", "AMOUNT_OUT_OF_RANGE"}),
        ("NaN", {"INVALID_AMOUNT"}),
        ("Infinity", {"INVALID_AMOUNT"}),
        ("99999999999999999.99", {"AMOUNT_OUT_OF_RANGE"}),
        ("-500 Cr", {"CONFLICTING_SIGN_NOTATION"}),
        ("(500) Cr", {"CONFLICTING_SIGN_NOTATION"}),
        ("-(500)", {"CONFLICTING_SIGN_NOTATION"}),
    ]:
        wb = _make_workbook_bytes(
            ar_rows=[["Alpha", "B-1", "2026-11-01", "2026-12-01", bad_amt, None, None, "Invoice"]],
            ap_rows=[],
        )
        res = parse_financial_workbook(wb, filename="bad.xlsx")
        assert res.status == "rejected", f"Expected rejection for {bad_amt}"
        assert _issue_codes(res) & expected_codes, f"{bad_amt}: {_issue_codes(res)}"

    # FI-R03: Overlong company_id / company_name rejected (no silent truncation)
    long_id_wb = _make_workbook_bytes(
        summary_rows=[
            ["Company ID", "X" * 81],
            ["Company Name", "Valid Co"],
            ["As of date", "2026-12-10"],
            ["Currency", "INR"],
            ["Cash and bank balance", "100.00"],
        ],
        ar_rows=[],
        ap_rows=[],
    )
    assert "FIELD_LENGTH_EXCEEDED" in _issue_codes(parse_financial_workbook(long_id_wb, filename="l1.xlsx"))

    long_name_wb = _make_workbook_bytes(
        summary_rows=[
            ["Company ID", "C1"],
            ["Company Name", "N" * 161],
            ["As of date", "2026-12-10"],
            ["Currency", "INR"],
            ["Cash and bank balance", "100.00"],
        ],
        ar_rows=[],
        ap_rows=[],
    )
    assert "FIELD_LENGTH_EXCEEDED" in _issue_codes(parse_financial_workbook(long_name_wb, filename="l2.xlsx"))

    # FI-R04: Allowlist rejects unknown non-blank transaction type
    unk_txn = _make_workbook_bytes(
        ar_rows=[["Alpha", "B-1", "2026-11-01", "2026-12-01", "500.00", "500.00", "0.00", "Barter Adjustment"]],
        ap_rows=[],
    )
    assert "UNSUPPORTED_TRANSACTION_TYPE" in _issue_codes(parse_financial_workbook(unk_txn, filename="t.xlsx"))

    # FI-R08: Row-level currency conflict rejected
    row_curr_wb = _make_workbook_bytes(
        headers=["Party", "Bill no", "Bill date", "Due date", "Pending amount", "Currency"],
        ar_rows=[["Alpha", "B-1", "2026-11-01", "2026-12-01", "500.00", "USD"]],
        ap_rows=[],
    )
    assert "UNSUPPORTED_CURRENCY" in _issue_codes(parse_financial_workbook(row_curr_wb, filename="c.xlsx"))

    # FI-R09: Explicit cached-value formula XML (<f>1+1</f><v>2</v>) rejected
    base = _make_workbook_bytes()
    with zipfile.ZipFile(io.BytesIO(base), "r") as zin:
        sheet1 = zin.read("xl/worksheets/sheet1.xml").decode("utf-8")
    # Inject a cached-value formula cell right before </sheetData>
    cached_xml = sheet1.replace(
        "</sheetData>",
        '<row r="99"><c r="A99"><f>1+1</f><v>2</v></c></row></sheetData>',
    ).encode("utf-8")
    cached_wb = _repack_zip(base, mutate_member={"xl/worksheets/sheet1.xml": cached_xml})
    assert "FORMULAS_NOT_ALLOWED" in _issue_codes(parse_financial_workbook(cached_wb, filename="cached.xlsx"))


@requires_pg
def test_fi_r05_r06_r07_r10_invariants_read_rls_concurrency_and_downgrade_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    mig = create_engine(MIGRATOR_URL)
    app_eng = create_engine(APP_URL)
    created_ws_ids: list[str] = []
    created_user_ids: list[str] = []

    try:
        with _make_client_and_env(monkeypatch) as client:
            provider: LocalTestAuthProvider = client.app.state.auth_provider
            owner_id, owner_hdr = _create_user_and_session(client, provider, f"fiown-{uuid4().hex[:8]}@example.test")
            created_user_ids.append(owner_id)

            ws_r = client.post("/api/v1/workspaces", json={"name": "FI WS", "slug": f"fi-{uuid4().hex[:8]}"}, headers=owner_hdr)
            assert ws_r.status_code == 201, ws_r.text
            ws_id = ws_r.json()["id"]
            created_ws_ids.append(ws_id)
            _grant_cfo_entitlement(mig, ws_id)

            with mig.connect() as conn:
                sess_id = str(
                    conn.execute(
                        text("SELECT id FROM public.auth_sessions WHERE user_id = :u AND status = 'active' LIMIT 1"),
                        {"u": owner_id},
                    ).scalar()
                )

            # FI-R05: Direct SQL call with inconsistent summary total rejected (22023)
            bad_summary = {
                "company_id": "C1",
                "company_name": "Bad Invariant Co",
                "as_of_date": "2026-12-10",
                "currency": "INR",
                "cash_and_bank": "100.00",
                "ar_control_total": "999.00",
                "ar_detail_total": "999.00",  # claims 999, but items sum to 0!
                "ap_detail_total": "0.00",
                "ar_reconciliation_status": "reconciled",
                "ap_reconciliation_status": "not_independently_reconciled",
                "ar_item_count": 0,
                "ap_item_count": 0,
                "ar_due_date_unknown_count": 0,
                "ar_due_date_unknown_total": "0.00",
                "ap_due_date_unknown_count": 0,
                "ap_due_date_unknown_total": "0.00",
            }
            with pytest.raises(DBAPIError) as exc_info:
                with Session(app_eng) as s:
                    s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": owner_id})
                    s.execute(
                        text(
                            "SELECT * FROM public.record_financial_upload("
                            ":w, :sid, repeat('b', 64), 'bad.xlsx', '1.0.0', '1.0.0', 'accepted', "
                            "CAST(:sum AS jsonb), CAST('[]' AS jsonb), CAST('[]' AS jsonb))"
                        ),
                        {"w": ws_id, "sid": sess_id, "sum": json.dumps(bad_summary)},
                    )
                    s.commit()
            assert "INVALID_FINANCIAL_INVARIANT" in str(exc_info.value)

            # FI-R10: Concurrent identical accepted uploads -> 1 persisted accepted row & 1 accepted audit
            wb_bytes = _make_workbook_bytes()

            def _do_upload() -> int:
                r = client.post(
                    f"/api/v1/workspaces/{ws_id}/financial-ingestion/uploads",
                    content=wb_bytes,
                    headers={**owner_hdr, "X-Filename": "conc.xlsx"},
                )
                return r.status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                codes = list(pool.map(lambda _: _do_upload(), range(2)))
            assert sorted(codes) in ([200, 201], [201, 201]) or set(codes) <= {200, 201}
            with mig.connect() as conn:
                up_cnt = conn.execute(
                    text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :w AND status = 'accepted'"),
                    {"w": ws_id},
                ).scalar()
                aud_cnt = conn.execute(
                    text(
                        "SELECT count(*) FROM public.audit_events "
                        "WHERE workspace_id = :w AND event_type = 'financial.upload.accepted'"
                    ),
                    {"w": ws_id},
                ).scalar()
                assert up_cnt == 1
                assert aud_cnt == 1

            # FI-R10: Downgrade refuses while accepted financial upload exists (2BP01)
            cfg = Config()
            cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
            prev_db_url = os.environ.get("DATABASE_URL")
            os.environ["DATABASE_URL"] = MIGRATOR_URL
            try:
                with pytest.raises(DBAPIError) as dg_exc:
                    command.downgrade(cfg, "20261214_0008")
                assert "Cannot downgrade 20261214_0009 while accepted financial uploads exist" in str(dg_exc.value)
            finally:
                if prev_db_url is None:
                    os.environ.pop("DATABASE_URL", None)
                else:
                    os.environ["DATABASE_URL"] = prev_db_url

            # FI-R06: Direct SQL SELECT returns 0 rows after entitlement revocation
            with Session(app_eng) as s:
                s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": owner_id})
                s.execute(text("SELECT set_config('app.current_workspace_id', :w, true)"), {"w": ws_id})
                assert s.execute(text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :w"), {"w": ws_id}).scalar() == 1

            with mig.begin() as conn:
                conn.execute(text("UPDATE public.agent_entitlements SET status = 'revoked' WHERE workspace_id = :w"), {"w": ws_id})

            with Session(app_eng) as s:
                s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": owner_id})
                s.execute(text("SELECT set_config('app.current_workspace_id', :w, true)"), {"w": ws_id})
                assert s.execute(text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :w"), {"w": ws_id}).scalar() == 0

            # Restore entitlement, revoke session, verify FI-R07 SESSION_REVOKED on direct call
            with mig.begin() as conn:
                conn.execute(text("UPDATE public.agent_entitlements SET status = 'trial' WHERE workspace_id = :w"), {"w": ws_id})
                conn.execute(text("UPDATE public.auth_sessions SET status = 'revoked', revoked_at = now() WHERE id = :sid"), {"sid": sess_id})

            with pytest.raises(DBAPIError) as sess_exc:
                with Session(app_eng) as s:
                    s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": owner_id})
                    s.execute(
                        text(
                            "SELECT * FROM public.record_financial_upload("
                            ":w, :sid, repeat('c', 64), 'rev.xlsx', '1.0.0', '1.0.0', 'rejected', "
                            "CAST('{\"ar_reconciliation_status\":\"not_evaluated\",\"ap_reconciliation_status\":\"not_evaluated\"}' AS jsonb), "
                            "CAST('[]' AS jsonb), CAST('[]' AS jsonb))"
                        ),
                        {"w": ws_id, "sid": sess_id},
                    )
                    s.commit()
            assert "SESSION_REVOKED" in str(sess_exc.value)
    finally:
        with mig.begin() as conn:
            for wid in created_ws_ids:
                conn.execute(text("DELETE FROM public.financial_validation_issues WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.financial_snapshot_items WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.financial_uploads WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.agent_entitlements WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.audit_events WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.workspace_memberships WHERE workspace_id = :w"), {"w": wid})
                conn.execute(text("DELETE FROM public.workspaces WHERE id = :w"), {"w": wid})
            for uid in created_user_ids:
                conn.execute(text("DELETE FROM public.audit_events WHERE actor_user_id = :u"), {"u": uid})
                conn.execute(text("DELETE FROM public.auth_sessions WHERE user_id = :u"), {"u": uid})
                conn.execute(text("DELETE FROM public.users WHERE id = :u"), {"u": uid})
        mig.dispose()
        app_eng.dispose()
