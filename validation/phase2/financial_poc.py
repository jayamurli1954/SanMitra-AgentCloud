"""Isolated Phase 2 workbook and deterministic finance proof of concept.

This is validation-only code. It neither imports nor changes product modules.
The additive Summary fields and optional gross/paid amounts are AgentCloud
proposal fields; the reference OfficeMitra template remains untouched.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
CENT = Decimal("0.01")
BUCKETS = ("1-30", "31-60", "61-90", "90+")


class ValidationError(ValueError):
    pass


def money(value: Any, field: str, *, required: bool = True) -> Decimal | None:
    if value in (None, ""):
        if required:
            raise ValidationError(f"{field} is required")
        return None
    try:
        result = Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValidationError(f"{field} must be a decimal amount") from exc
    if not result.is_finite():
        raise ValidationError(f"{field} must be finite")
    if result < 0:
        raise ValidationError(f"{field} cannot be negative; credit notes need separate handling")
    return result


def iso_date(value: Any, field: str, *, required: bool = True) -> date | None:
    if value in (None, ""):
        if required:
            raise ValidationError(f"{field} is required")
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValidationError(f"{field} must be ISO or an accepted Indian date")


def build_demo_workbook(*, changes: dict[str, Any] | None = None) -> bytes:
    """Create a fictional synthetic workbook; changes supports negative fixtures."""
    changes = changes or {}
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    values = [
        ("Company ID", "SM-DEMO-001"),
        ("Company Name", "SanMitra Demo Enterprises Pvt. Ltd."),
        ("As of date", "2026-12-10"),
        ("Currency", "INR"),
        ("Cash and bank balance", "125000.00"),
        ("Income FYTD", "900000.00"),
        ("Expense FYTD", "600000.00"),
        ("Receivables control total", "55000.00"),
        ("Payables control total", "35000.00"),
    ]
    for key, value in values:
        summary.append([key, changes.get(key, value)])
    headers = ["Party", "Bill no", "Bill date", "Due date", "Pending amount", "Original amount", "Paid amount"]
    ar = wb.create_sheet("Receivables")
    ar.append(headers)
    ar_rows = [
        ["Amber Retail", "AR-001", "2026-09-10", "2026-12-05", "25000.00", "30000.00", "5000.00"],
        ["Birch Traders", "AR-002", "2026-09-30", "2026-10-20", "15000.00", "15000.00", "0.00"],
        ["Cedar Works", "AR-003", "2026-12-01", "2027-01-10", "10000.00", "10000.00", "0.00"],
        ["Delta Services", "AR-004", "2026-09-01", None, "5000.00", "5000.00", "0.00"],
    ]
    for row in ar_rows:
        ar.append(row)
    ap = wb.create_sheet("Payables")
    ap.append(headers)
    ap_rows = [
        ["Eastern Supply", "AP-001", "2026-12-01", "2026-12-09", "15000.00", "15000.00", "0.00"],
        ["Forest Packaging", "AP-002", "2026-08-20", "2026-10-01", "8000.00", "8000.00", "0.00"],
        ["Granite Logistics", "AP-003", "2026-12-05", "2027-02-01", "8000.00", "8000.00", "0.00"],
        ["Harbor Services", "AP-004", "2026-12-01", None, "4000.00", "4000.00", "0.00"],
    ]
    for row in ap_rows:
        ap.append(row)
    for sheet_name, row_number, column_number, value in changes.get("cells", []):
        wb[sheet_name].cell(row=row_number, column=column_number, value=value)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _read_summary(ws) -> tuple[dict[str, Any], dict[str, int]]:
    fields: dict[str, Any] = {}
    rows: dict[str, int] = {}
    for row_no, row in enumerate(ws.iter_rows(min_row=1, values_only=True), start=1):
        if len(row) < 2 or row[0] in (None, ""):
            continue
        key = str(row[0]).strip().casefold()
        if key in fields:
            raise ValidationError(f"duplicate Summary field: {row[0]}")
        fields[key] = row[1]
        rows[key] = row_no
    required = ("company id", "company name", "as of date", "currency", "cash and bank balance")
    missing = [key for key in required if fields.get(key) in (None, "")]
    if missing:
        raise ValidationError("missing Summary field(s): " + ", ".join(missing))
    currency = str(fields["currency"]).strip().upper()
    if currency != "INR":
        raise ValidationError("only INR is supported in this Phase 2 PoC")
    return fields, rows


def _read_items(ws, side: str, as_of: date) -> list[dict[str, Any]]:
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise ValidationError(f"{side} sheet is empty and has no header")
    headers = [str(v or "").strip().casefold() for v in rows[0]]
    required = ("party", "bill no", "bill date", "due date", "pending amount")
    missing = [name for name in required if name not in headers]
    if missing:
        raise ValidationError(f"{side} missing header(s): " + ", ".join(missing))
    ix = {name: headers.index(name) for name in headers if name}
    seen: set[tuple[str, str]] = set()
    result = []
    for excel_row, row in enumerate(rows[1:], start=2):
        if not any(v not in (None, "") for v in row):
            continue
        get = lambda key: row[ix[key]] if ix[key] < len(row) else None
        party = str(get("party") or "").strip()
        bill_no = str(get("bill no") or "").strip()
        if not party or not bill_no:
            raise ValidationError(f"{side} row {excel_row} requires Party and Bill no")
        unique = (party.casefold(), bill_no.casefold())
        if unique in seen:
            raise ValidationError(f"duplicate {side} invoice {bill_no} at row {excel_row}")
        seen.add(unique)
        bill_date = iso_date(get("bill date"), f"{side} row {excel_row} Bill date")
        if bill_date > as_of:
            raise ValidationError(f"{side} row {excel_row} Bill date is after the reporting date")
        due_date = iso_date(get("due date"), f"{side} row {excel_row} Due date", required=False)
        pending = money(get("pending amount"), f"{side} row {excel_row} Pending amount")
        original = money(get("original amount"), f"{side} row {excel_row} Original amount", required=False) if "original amount" in ix else None
        paid = money(get("paid amount"), f"{side} row {excel_row} Paid amount", required=False) if "paid amount" in ix else None
        if (original is None) != (paid is None):
            raise ValidationError(f"{side} row {excel_row} must provide both Original amount and Paid amount")
        if original is not None and original - paid != pending:
            raise ValidationError(f"{side} row {excel_row} Original minus Paid must equal Pending amount")
        reference = due_date or bill_date
        days = max(0, (as_of - reference).days)
        overdue = reference < as_of
        bucket = next((b for b, cap in zip(BUCKETS, (30, 60, 90, 10**9)) if overdue and days <= cap), None)
        result.append({
            "party": party, "bill_no": bill_no, "bill_date": bill_date.isoformat(),
            "due_date": due_date.isoformat() if due_date else None,
            "pending": pending, "source_row": excel_row,
            "days_overdue": days if overdue else 0, "overdue": overdue, "bucket": bucket,
        })
    return result


def parse_workbook(content: bytes) -> dict[str, Any]:
    if not content:
        raise ValidationError("workbook is empty")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValidationError("workbook exceeds 5 MiB")
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise ValidationError("malformed or unsupported XLSX workbook") from exc
    for name in ("Summary", "Receivables", "Payables"):
        if name not in wb.sheetnames:
            raise ValidationError(f"missing required worksheet: {name}")
    fields, summary_rows = _read_summary(wb["Summary"])
    as_of = iso_date(fields["as of date"], "As of date")
    cash = money(fields["cash and bank balance"], "Cash and bank balance")
    income = money(fields.get("income fytd"), "Income FYTD", required=False)
    expense = money(fields.get("expense fytd"), "Expense FYTD", required=False)
    ar = _read_items(wb["Receivables"], "Receivables", as_of)
    ap = _read_items(wb["Payables"], "Payables", as_of)
    totals = {"receivables": sum((x["pending"] for x in ar), Decimal("0.00")), "payables": sum((x["pending"] for x in ap), Decimal("0.00"))}
    for side, label in (("receivables", "receivables control total"), ("payables", "payables control total")):
        if fields.get(label) not in (None, ""):
            control = money(fields[label], label)
            if totals[side] != control:
                raise ValidationError(f"{label} does not match open-item detail")
    company_name = str(fields["company name"]).strip()
    company_id = str(fields["company id"]).strip()
    if not company_name or not company_id:
        raise ValidationError("company identity cannot be blank")
    return {
        "company_id": company_id, "company_name": company_name,
        "as_of": as_of, "currency": "INR", "cash": cash,
        "income_fytd": income, "expense_fytd": expense,
        "summary_rows": summary_rows, "receivables": ar, "payables": ap,
        "totals": totals,
    }


def business_brief(snapshot: dict[str, Any]) -> dict[str, Any]:
    as_of = snapshot["as_of"]
    results: dict[str, Any] = {}
    evidence: list[dict[str, Any]] = [{"metric": "cash", "source": "Summary", "rows": [snapshot["summary_rows"]["cash and bank balance"]]}]
    for side in ("receivables", "payables"):
        items = snapshot[side]
        total = sum((item["pending"] for item in items), Decimal("0.00"))
        overdue = [item for item in items if item["overdue"]]
        overdue_total = sum((item["pending"] for item in overdue), Decimal("0.00"))
        buckets = {b: sum((item["pending"] for item in overdue if item["bucket"] == b), Decimal("0.00")) for b in BUCKETS}
        results[side] = {"open_total": total, "overdue_total": overdue_total, "overdue_count": len(overdue), "overdue_buckets": buckets}
        evidence.append({"metric": f"{side}_open_total", "source": side.title(), "rows": [x["source_row"] for x in items]})
        evidence.append({"metric": f"{side}_overdue", "source": side.title(), "rows": [x["source_row"] for x in overdue]})
    warnings = []
    for side in ("receivables", "payables"):
        missing_due = [x for x in snapshot[side] if x["due_date"] is None]
        if missing_due:
            warnings.append(f"{len(missing_due)} {side} item(s) have no due date; bill date was used for ageing.")
    if snapshot["income_fytd"] is None or snapshot["expense_fytd"] is None:
        warnings.append("FYTD income or expense is incomplete; profitability and cash-cover metrics are not reported.")
    return {
        "company": snapshot["company_name"], "as_of": as_of.isoformat(), "currency": snapshot["currency"],
        "cash": snapshot["cash"], "receivables": results["receivables"], "payables": results["payables"],
        "warnings": warnings, "evidence": evidence,
        "actions": [
            "Review overdue receivables by oldest due date and confirm collection status.",
            "Review overdue supplier balances and payment priorities against the current cash position.",
        ],
    }


def build_demo_file(path: str) -> None:
    with open(path, "wb") as handle:
        handle.write(build_demo_workbook())


if __name__ == "__main__":
    import json
    from pathlib import Path
    fixture = Path(__file__).parent / "fixtures" / "sanmitra_demo_enterprises.xlsx"
    build_demo_file(str(fixture))
    snapshot = parse_workbook(fixture.read_bytes())
    brief = business_brief(snapshot)
    def render(value):
        return {k: render(v) for k, v in value.items()} if isinstance(value, dict) else [render(v) for v in value] if isinstance(value, list) else str(value) if isinstance(value, Decimal) else value
    print(json.dumps(render(brief), ensure_ascii=False, indent=2))
