"""B1 tests through the same authenticated API as the customer client."""
import hashlib
import io
import json
import zipfile
from xml.etree import ElementTree
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from tests.test_financial_ingestion_3c import _make_workbook_bytes
from tests.test_phase_3f2_acceptance import (
    APP_URL, AS_OF, AUTH_SYNC_URL, MIGRATOR_URL, _cleanup_workspace_and_user,
    _seed_authorized_context, requires_pg,
)

EXPECTED = json.loads(Path(__file__).with_name("b1_expected.json").read_text())


def workbook(case, revision=1, reverse=False):
    summary = [["Company ID", "B1-" + case], ["Company Name", f"Synthetic {case} {revision}"],
               ["As of date", AS_OF.isoformat()], ["Currency", "USD" if case == "currency" else "INR"],
               ["Cash and bank balance", "0.00"]]
    ar, ap = [], []

    def row(party, doc, days, amount, kind):
        due = (AS_OF + timedelta(days=days)).isoformat() if days is not None else None
        return [party, doc, "2026-01-01", due, amount, None, None, kind]

    if case == "service":
        ar = [row("A", "A1", -1, "60.005", "Invoice"), row("B", "B1", None, "30", "Invoice")]
    elif case == "aging":
        ar = [row("A", str(i), d, "1", "Invoice") for i, d in enumerate([0,-1,-30,-31,-60,-61,-90,-91])]
    elif case == "manufacturing":
        ap = [row("B" if d == 31 else "A", str(i), d, amt, "Bill")
              for i, (d, amt) in enumerate([(0,"10"),(7,"10"),(8,"10"),(14,"10"),
                                            (15,"10"),(30,"20"),(31,"10")])]
        summary.append(["Payables control total", "80"])
    elif case in {"credit note", "advance", "overpayment", "duplicate", "mismatch", "maximum"}:
        kind = case if case in {"credit note", "advance", "overpayment"} else "Invoice"
        ar = [row("A", "01", 0, "9999999999999999.99" if case == "maximum" else "10", kind)]
        if case == "duplicate":
            ar *= 2
        if case == "mismatch":
            summary.append(["Receivables control total", "11"])
    if reverse:
        ar.reverse()
        ap.reverse()
    # Freeze package metadata so equivalent fixtures have identical upload hashes.
    payload = _make_workbook_bytes(summary_rows=summary, ar_rows=ar, ap_rows=ap)
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(payload)) as source, zipfile.ZipFile(output, "w") as dest:
        for name in sorted(source.namelist()):
            content = source.read(name)
            if name == "docProps/core.xml":
                root = ElementTree.fromstring(content)
                for field in ("created", "modified"):
                    root.find("{http://purl.org/dc/terms/}" + field).text = "2026-12-14T00:00:00Z"
                content = ElementTree.tostring(root, encoding="utf-8")
            dest.writestr(zipfile.ZipInfo(name), content, compress_type=zipfile.ZIP_DEFLATED)
    return output.getvalue()


def test_b1_fixture_reproducibility():
    assert workbook("service") == workbook("service")
    assert workbook("service") != workbook("service", reverse=True)


@pytest.fixture
def workspace(monkeypatch):
    for value in (APP_URL, MIGRATOR_URL, AUTH_SYNC_URL):
        target = make_url(value)
        assert target.host in {"localhost", "127.0.0.1"} and target.database == "agentcloud_test"
    engine = create_engine(MIGRATOR_URL)
    contexts = []

    def create():
        client, api, _, headers, user, ws, *_ = _seed_authorized_context(monkeypatch, engine, uuid4().hex[:10])
        contexts.append((client, ws, user))
        return api, headers, f"/api/v1/workspaces/{ws}"

    yield create
    for client, ws, user in reversed(contexts):
        _cleanup_workspace_and_user(engine, ws, user)
        client.__exit__(None, None, None)
    engine.dispose()


def upload(ctx, data):
    api, headers, base = ctx
    return api.post(base + "/financial-ingestion/uploads", headers={**headers, "X-Filename":"synthetic.xlsx",
                    "Content-Type":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}, content=data)


@requires_pg
@pytest.mark.parametrize("case", EXPECTED)
def test_b1_financial_journey(workspace, case):
    ctx = workspace()
    api, headers, base = ctx
    data = b"invalid" if case == "invalid" else workbook(case)
    response = upload(ctx, data)
    want = EXPECTED[case]
    result = response.json()
    if isinstance(want, str):
        assert response.status_code == 422 and not result["report_eligible"]
        assert want in {issue["code"] for issue in result["issues"]}
        assert api.get(base + "/cfo/uploads/" + result["upload_id"] + "/business-brief", headers=headers).status_code == 409
        return
    assert response.status_code == 201 and result["report_eligible"] and not result["raw_file_retained"]
    uid = result["upload_id"]
    url = base + "/cfo/uploads/" + uid
    query = {"evaluation_date": AS_OF.isoformat()}
    intel = api.get(url + "/intelligence", headers=headers, params=query).json()
    brief = api.get(url + "/business-brief", headers=headers, params=query).json()
    assert brief == api.get(url + "/business-brief", headers=headers, params=query).json()
    assert brief["intelligence"] == intel
    digest = hashlib.sha256(data).hexdigest()
    assert digest == intel["lineage"]["content_sha256"]
    for output in ("markdown", "plain_text"):
        assert digest in brief[output]
        ungrouped = brief[output].replace(",", "")
        assert "Total Receivables: ₹" + want["ar"] + " " in ungrouped
        assert "Total Payables: ₹" + want["ap"] + " " in ungrouped
    ar, ap = intel["receivables"], intel["payables"]
    assert [ar["total_outstanding"], ap["total_outstanding"]] == [want["ar"], want["ap"]]
    if "overdue" in want:
        assert ar["confirmed_overdue"]["total"] == want["overdue"]
    if case == "service":
        assert ar["due_date_unknown"]["total"] == want["unknown"]
        assert ar["concentration"]["top_1_share_pct"] == want["customer_top_pct"]
        assert result["ar_reconciliation_status"] == "not_independently_reconciled"
        items = api.get(base + "/financial-ingestion/uploads/" + uid + "/items", headers=headers).json()["items"]
        assert [(i["bill_no"], i["source_sheet"], i["source_row"]) for i in items] == [
            ("A1","Receivables",2), ("B1","Receivables",3)]
        assert "90.01" in brief["markdown"] and "90.01" in brief["plain_text"]
    if case == "manufacturing":
        assert result["ap_reconciliation_status"] == "reconciled"
        assert ap["concentration"]["top_1_share_pct"] == want["supplier_top_pct"]
        assert [intel["cash_and_liquidity"]["horizons"][h]["identified_obligations"]
                for h in ("7d","14d","30d")] == want["obligations"]
    if case == "aging":
        assert [ar["aging_buckets"][b]["total"] for b in ("1_30","31_60","61_90","91_plus")] == want["buckets"]
        shuffled = upload(ctx, workbook(case, reverse=True)).json()["upload_id"]
        other = api.get(base + "/cfo/uploads/" + shuffled + "/intelligence", headers=headers, params=query).json()
        assert other["receivables"]["aging_buckets"] == ar["aging_buckets"]


@requires_pg
def test_b1_company_histories(workspace):
    first, second = workspace(), workspace()
    uid = upload(second, workbook("service")).json()["upload_id"]
    for n in range(1, 27):
        response = upload(first, workbook("zero", revision=n))
        assert response.status_code == 201 and response.json()["version_number"] == n
    api, headers, base = first
    page = api.get(base + "/financial-ingestion/uploads?limit=25&offset=25", headers=headers).json()
    assert page["total"] == 26 and [r["version_number"] for r in page["uploads"]] == [1]
    assert api.get(base + "/cfo/uploads/" + uid + "/business-brief", headers=headers).status_code == 404
    assert api.get(second[2] + "/financial-ingestion/uploads", headers=headers).status_code in {403, 404}
