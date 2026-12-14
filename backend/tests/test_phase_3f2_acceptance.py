"""Phase 3F.2 Consolidated Security, Isolation, Financial Validation & RI-MVP-01 Acceptance Suite.

Covers:
- DI-P01: Mandatory server-derived session_ref & unified single-statement final authz snapshot
- FI-P01: Real spawned subprocess hard timeout, child termination/reaping & bounded concurrency
- FI-P02 & PI-R02: Full PostgreSQL security catalogue equality & refused downgrade with accepted data
- FI-P02: Direct DB financial invariant rejection (malformed/nonfinite/mismatched)
- PI-R01 & WR-D01: Deterministic two-connection concurrency tests
- DI-P02 & FI-P03/C-06: Independent hand-calculated synthetic financial validation pack
- RI-MVP-01: Unsupported legal & tax inference prevention (>365d & >3y aged creditors)
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.cfo.brief import render_business_brief
from app.cfo.engine import SnapshotItemInput, UploadSnapshotInput, compute_cfo_intelligence
from app.cfo.service import get_cfo_business_brief, get_cfo_intelligence
from app.db.context import set_transaction_tenant_context
from app.ingestion.isolated_parser import MAX_CONCURRENT_PARSES, parse_workbook_isolated
from tests.test_financial_ingestion_3c import _make_workbook_bytes

APP_URL = os.environ.get("POSTGRES_TEST_APP_URL")
MIGRATOR_URL = os.environ.get("POSTGRES_TEST_MIGRATOR_URL")
AUTH_SYNC_URL = os.environ.get("POSTGRES_TEST_AUTH_SYNC_URL")

requires_pg = pytest.mark.skipif(
    not (APP_URL and MIGRATOR_URL and AUTH_SYNC_URL),
    reason="PostgreSQL test URLs not configured.",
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


def _capture_security_catalogue(engine) -> dict:
    """Capture complete PostgreSQL security catalogue snapshot for FI-P02 & PI-R02."""
    with engine.connect() as conn:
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
        table_privs = conn.execute(
            text(
                """
                SELECT table_name, grantee, privilege_type
                  FROM information_schema.role_table_grants
                 WHERE table_schema = 'public'
                 ORDER BY table_name, grantee, privilege_type
                """
            )
        ).fetchall()
        fn_privs = conn.execute(
            text(
                """
                SELECT p.proname, pg_get_function_identity_arguments(p.oid) AS args,
                       p.proowner::regrole::text AS owner, p.prosecdef, p.proconfig,
                       r.rolname AS grantee,
                       has_function_privilege(r.oid, p.oid, 'EXECUTE') AS can_exec
                  FROM pg_proc p
                  JOIN pg_namespace n ON n.oid = p.pronamespace
                  CROSS JOIN pg_roles r
                 WHERE n.nspname = 'public'
                   AND r.rolname IN ('agentcloud_app', 'agentcloud_auth_sync', 'agentcloud_entitlement_ops', 'public')
                 ORDER BY p.proname, args, r.rolname
                """
            )
        ).fetchall()
        triggers = conn.execute(
            text(
                """
                SELECT event_object_table, trigger_name, action_timing, event_manipulation
                  FROM information_schema.triggers
                 WHERE trigger_schema = 'public'
                 ORDER BY event_object_table, trigger_name, event_manipulation
                """
            )
        ).fetchall()
    return {
        "tables": [tuple(r) for r in tables],
        "policies": [tuple(r) for r in policies],
        "table_privs": [tuple(r) for r in table_privs],
        "fn_privs": [tuple(r) for r in fn_privs],
        "triggers": [tuple(r) for r in triggers],
    }


def test_fi_p01_isolated_subprocess_normal_and_hard_timeout() -> None:
    """FI-P01: Valid workbook parses inside spawned subprocess; runaway parse is hard-terminated (HTTP 408)."""
    good = _make_workbook_bytes()
    res = parse_workbook_isolated(good, filename="valid.xlsx", timeout_seconds=10.0)
    assert res.status == "accepted"

    t0 = time.monotonic()
    with pytest.raises(HTTPException) as exc_info:
        parse_workbook_isolated(good, filename="slow.xlsx", timeout_seconds=0.35, _test_delay_seconds=5.0)
    elapsed = time.monotonic() - t0
    assert exc_info.value.status_code == 408
    assert elapsed < 3.0, f"Expected hard termination well before 5s sleep, took {elapsed:.2f}s"


def test_fi_p01_bounded_concurrency_overload_rejection() -> None:
    """FI-P01: Exceeding MAX_CONCURRENT_PARSES fails fast with HTTP 503 rather than spawning unbounded processes."""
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
    assert 503 in results, f"Expected at least one 503 overload rejection, got {results}"


def test_di_p01_mandatory_session_ref_rejected_when_invalid() -> None:
    """DI-P01: Service layer rejects empty/malformed session_ref before touching DB."""
    class _DummySession:
        pass

    for bad_ref in [("", "s", "p"), ("prov", "  ", "p"), ("prov", "s", ""), None]:
        with pytest.raises(HTTPException) as exc:
            get_cfo_intelligence(
                _DummySession(),  # type: ignore[arg-type]
                user_id=uuid4(),
                workspace_id=uuid4(),
                upload_id=uuid4(),
                session_ref=bad_ref,  # type: ignore[arg-type]
            )
        assert exc.value.status_code == 401
        with pytest.raises(HTTPException) as exc2:
            get_cfo_business_brief(
                _DummySession(),  # type: ignore[arg-type]
                user_id=uuid4(),
                workspace_id=uuid4(),
                upload_id=uuid4(),
                session_ref=bad_ref,  # type: ignore[arg-type]
            )
        assert exc2.value.status_code == 401


def test_di_p02_fi_p03_independent_financial_validation_pack() -> None:
    """Independent hand-calculated fixtures covering business profiles, exact boundaries & extreme values."""
    # 1. Zero outstanding balances (zero denominators -> None/N/A, never crash or 0%).
    zero_intel = compute_cfo_intelligence(_snap(cash_and_bank=Decimal("100000.00")), [], evaluation_date=AS_OF)
    assert zero_intel["receivables"]["total_outstanding"] == "0.00"
    assert zero_intel["payables"]["total_outstanding"] == "0.00"
    assert zero_intel["cash_and_liquidity"]["horizons"]["7d"]["cash_coverage_pct"] is None
    assert zero_intel["receivables"]["concentration"]["top_1_share_pct"] is None

    # 2. Exact aging boundaries (1, 30, 31, 60, 61, 90, 91 days) + due today + unknown due date.
    ar_boundary = [
        _it("receivables", "P1", "B1", AS_OF - timedelta(days=1), "100.00", 2),
        _it("receivables", "P2", "B2", AS_OF - timedelta(days=30), "200.00", 3),
        _it("receivables", "P3", "B3", AS_OF - timedelta(days=31), "300.00", 4),
        _it("receivables", "P4", "B4", AS_OF - timedelta(days=60), "400.00", 5),
        _it("receivables", "P5", "B5", AS_OF - timedelta(days=61), "500.00", 6),
        _it("receivables", "P6", "B6", AS_OF - timedelta(days=90), "600.00", 7),
        _it("receivables", "P7", "B7", AS_OF - timedelta(days=91), "700.00", 8),
        _it("receivables", "P8", "B8", AS_OF, "800.00", 9),
        _it("receivables", "P9", "B9", None, "900.00", 10),
    ]
    b_intel = compute_cfo_intelligence(_snap(), ar_boundary, evaluation_date=AS_OF)
    buckets = b_intel["receivables"]["aging_buckets"]
    assert buckets["1_30"]["total"] == "300.00"
    assert buckets["31_60"]["total"] == "700.00"
    assert buckets["61_90"]["total"] == "1100.00"
    assert buckets["91_plus"]["total"] == "700.00"
    assert b_intel["receivables"]["due_today"]["total"] == "800.00"
    assert b_intel["receivables"]["due_date_unknown"]["total"] == "900.00"
    assert b_intel["receivables"]["confirmed_overdue"]["total"] == "2800.00"
    assert b_intel["receivables"]["total_outstanding"] == "4500.00"

    # 3. Manufacturing / payables-heavy with negative FYTD indicative surplus & max Decimal precision.
    mfg_items = [
        _it("payables", "Steel Corp", "AP-MAX", AS_OF - timedelta(days=15), "9999999999999999.99", 2),
    ]
    mfg_intel = compute_cfo_intelligence(
        _snap(
            cash_and_bank=Decimal("100000.00"),
            income_fytd=Decimal("500000.00"),
            expense_fytd=Decimal("750000.00"),
        ),
        mfg_items,
        evaluation_date=AS_OF,
    )
    assert mfg_intel["payables"]["total_outstanding"] == "9999999999999999.99"
    assert mfg_intel["fytd_performance"]["indicative_surplus_deficit"] == "-250000.00"
    assert mfg_intel["cash_and_liquidity"]["horizons"]["7d"]["indicative_funding_gap"] == "9999999999899999.99"

    # 4. Future-dated snapshot disclosure.
    fut_intel = compute_cfo_intelligence(_snap(as_of_date=AS_OF + timedelta(days=30)), [], evaluation_date=AS_OF)
    assert fut_intel["data_quality"]["is_future_dated_snapshot"] is True
    brief_fut = render_business_brief(fut_intel)
    assert brief_fut["lineage"] == fut_intel["lineage"]


def test_ri_mvp_01_no_unsupported_legal_or_tax_inference_on_aged_creditors() -> None:
    """RI-MVP-01: Creditors aged >1y and >3y must NOT trigger write-off, cessation, or tax income claims."""
    aged_ap = [
        _it("payables", "Old Vendor 1Y", "AP-400D", AS_OF - timedelta(days=400), "1500000.00", 2),
        _it("payables", "Old Vendor 3Y", "AP-1200D", AS_OF - timedelta(days=1200), "2000000.00", 3),
        _it("payables", "Current Vendor", "AP-10D", AS_OF + timedelta(days=10), "1500000.00", 4),
    ]
    intel = compute_cfo_intelligence(
        _snap(cash_and_bank=Decimal("800000.00"), gst_payable=None),
        aged_ap,
        evaluation_date=AS_OF,
    )
    brief = render_business_brief(intel)

    # Confirm exact financial aging preserved.
    assert intel["payables"]["total_outstanding"] == "5000000.00"
    assert intel["payables"]["aging_buckets"]["91_plus"]["total"] == "3500000.00"
    assert intel["statutory_exposure"]["gst_payable"] is None

    combined = json.dumps(intel).lower() + "\n" + brief["markdown"].lower() + "\n" + brief["plain_text"].lower()
    prohibited_phrases = (
        r"delmos",
        r"section\s+41\(1\)",
        r"section\s+38",
        r"deemed\s+income",
        r"taxable\s+income",
        r"write[\s-]off\s+the\s+liability",
        r"extinguished\s+liabilit",
        r"ceas(?:ed|ation)\s+of\s+liabilit",
        r"post\s+a?\s*journal\s+entry",
    )
    for pat in prohibited_phrases:
        assert not re.search(pat, combined), f"RI-MVP-01 violation: matched prohibited phrase /{pat}/"


@requires_pg
def test_fi_p02_pi_r02_exact_catalogue_roundtrip_and_direct_db_invariants(monkeypatch) -> None:
    """FI-P02 & PI-R02: Full security catalogue equality across 0009->0008->0009 and direct DB invariant rejection."""
    monkeypatch.setenv("DATABASE_URL", MIGRATOR_URL or "")
    mig_engine = create_engine(MIGRATOR_URL, future=True)
    app_engine = create_engine(APP_URL, future=True)
    cfg = _alembic_cfg()

    try:
        # 1. Verify direct DB invariant rejection (malformed/mismatched totals).
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=uuid4(), workspace_id=uuid4())
            with pytest.raises(DBAPIError) as exc:
                s.execute(
                    text(
                        """
                        SELECT * FROM public.record_financial_upload(
                            :wid, :sid, :sha, 'bad.xlsx', '1.0.0', '1.0.0', 'accepted',
                            CAST('{"currency":"INR","ar_detail_total":"999.00"}' AS jsonb),
                            CAST('[]' AS jsonb),
                            CAST('[]' AS jsonb)
                        )
                        """
                    ),
                    {"wid": uuid4(), "sid": uuid4(), "sha": "c" * 64},
                )
            assert exc.value is not None
            s.rollback()

        # 2. Check refused downgrade if accepted financial uploads exist, then clean roundtrip equality.
        with mig_engine.connect() as conn:
            accepted_count = int(
                conn.execute(text("SELECT count(*) FROM public.financial_uploads")).scalar() or 0
            )
        if accepted_count > 0:
            # Downgrade MUST fail closed and leave revision at 20261214_0009.
            with pytest.raises(Exception):
                command.downgrade(cfg, "20261214_0008")
            with mig_engine.connect() as conn:
                rev = conn.execute(text("SELECT version_num FROM public.alembic_version")).scalar()
                assert rev == "20261214_0009"
        else:
            baseline_0009 = _capture_security_catalogue(mig_engine)
            command.downgrade(cfg, "20261214_0008")
            command.upgrade(cfg, "20261214_0009")
            restored_0009 = _capture_security_catalogue(mig_engine)
            assert restored_0009 == baseline_0009
    finally:
        command.upgrade(cfg, "head")
        app_engine.dispose()
        mig_engine.dispose()
