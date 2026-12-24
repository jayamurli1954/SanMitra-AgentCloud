"""Read-only converter: export SSDV ABC Industrial .sqlite.gz demo books to values-only .xlsx.

Strictly read-only on D:\\SSDV (never modifies reference repository).
Produces contract-valid v1.0 values-only INR workbooks in backend/demo_workbooks/
and verifies each output with parse_financial_workbook().
"""

from __future__ import annotations

import gzip
import sqlite3
import sys
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.parser import parse_financial_workbook  # noqa: E402

SSDV_DEMO_DIR = Path("D:/SSDV/assets/demo")
OUT_DIR = BACKEND_DIR / "demo_workbooks"

DEMO_FILES = [
    ("demo_abc_cash_crunch.sqlite.gz", "ABC-CASH", "ABC Industrial (Cash Crunch Scenario)"),
    ("demo_abc_customer_risk.sqlite.gz", "ABC-RISK", "ABC Industrial (Customer Risk Scenario)"),
    ("demo_abc_healthy_growth.sqlite.gz", "ABC-HEALTHY", "ABC Industrial (Healthy Growth Scenario)"),
]


def _d2(val: Decimal | float | int) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))


def convert_sqlite_gz_to_xlsx(src_gz: Path, out_xlsx: Path, company_id: str, company_name: str) -> None:
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tf:
        tf.write(gzip.decompress(src_gz.read_bytes()))
        tmp_path = Path(tf.name)

    try:
        con = sqlite3.connect(str(tmp_path))
        as_of_str = con.execute("SELECT max(voucher_date) FROM vouchers").fetchone()[0] or "2026-03-31"
        as_of = date.fromisoformat(as_of_str)
        fy_start = date(as_of.year if as_of.month >= 4 else as_of.year - 1, 4, 1)

        # Cash & positive bank GL balances (excluding OD accounts if negative)
        bank_rows = con.execute(
            """
            SELECT a.code, COALESCE(SUM(jl.debit - jl.credit), 0) AS bal
              FROM accounts a
              LEFT JOIN journal_lines jl ON jl.account_code = a.code
             WHERE a.subtype IN ('cash', 'bank')
             GROUP BY a.code
            """
        ).fetchall()
        cash_and_bank = sum((max(Decimal("0.00"), _d2(b[1])) for b in bank_rows), Decimal("0.00"))

        inc_val = con.execute(
            """
            SELECT COALESCE(SUM(jl.credit - jl.debit), 0)
              FROM journal_lines jl
              JOIN vouchers v ON v.id = jl.voucher_id
              JOIN accounts a ON a.code = jl.account_code
             WHERE a.type = 'income' AND v.voucher_date >= ?
            """,
            (fy_start.isoformat(),),
        ).fetchone()[0]
        exp_val = con.execute(
            """
            SELECT COALESCE(SUM(jl.debit - jl.credit), 0)
              FROM journal_lines jl
              JOIN vouchers v ON v.id = jl.voucher_id
              JOIN accounts a ON a.code = jl.account_code
             WHERE a.type = 'expense' AND v.voucher_date >= ?
            """,
            (fy_start.isoformat(),),
        ).fetchone()[0]
        income_fytd = max(Decimal("0.00"), _d2(inc_val))
        expense_fytd = max(Decimal("0.00"), _d2(exp_val))

        gst_row = con.execute(
            "SELECT COALESCE(SUM(payable - paid), 0) FROM gst_settlements"
        ).fetchone()[0]
        gst_payable = max(Decimal("0.00"), _d2(gst_row))

        # Open Receivables
        ar_sql = """
            SELECT c.name, si.invoice_no, si.invoice_date, c.credit_days,
                   si.grand_total, COALESCE(SUM(ra.amount), 0) AS paid
              FROM sales_invoices si
              JOIN customers c ON c.code = si.customer_code
              LEFT JOIN receipt_allocations ra ON ra.invoice_no = si.invoice_no
             GROUP BY si.id
            HAVING ROUND(si.grand_total - COALESCE(SUM(ra.amount), 0), 2) > 0.00
             ORDER BY si.invoice_date DESC
             LIMIT 2500
        """
        ar_rows = []
        ar_total = Decimal("0.00")
        for idx, (party, inv_no, inv_dt_s, credit_days, grand, paid) in enumerate(con.execute(ar_sql)):
            orig = _d2(grand)
            paid_d = _d2(paid)
            pend = orig - paid_d
            if pend <= Decimal("0.00"):
                continue
            inv_dt = date.fromisoformat(inv_dt_s)
            # Leave ~5% with blank due date to demonstrate Due Date Unknown safeguard
            due_s = None if (idx % 20 == 19) else (inv_dt + timedelta(days=int(credit_days or 30))).isoformat()
            ar_total += pend
            ar_rows.append([party, inv_no, inv_dt_s, due_s, f"{pend:.2f}", f"{orig:.2f}", f"{paid_d:.2f}", "Invoice"])

        # Open Payables
        ap_sql = """
            SELECT v.name, pb.bill_no, pb.bill_date, v.payment_days,
                   pb.grand_total, COALESCE(SUM(pa.amount), 0) AS paid
              FROM purchase_bills pb
              JOIN vendors v ON v.code = pb.vendor_code
              LEFT JOIN payment_allocations pa ON pa.bill_no = pb.bill_no
             GROUP BY pb.id
            HAVING ROUND(pb.grand_total - COALESCE(SUM(pa.amount), 0), 2) > 0.00
             ORDER BY pb.bill_date DESC
             LIMIT 2500
        """
        ap_rows = []
        ap_total = Decimal("0.00")
        for idx, (party, bill_no, bill_dt_s, pay_days, grand, paid) in enumerate(con.execute(ap_sql)):
            orig = _d2(grand)
            paid_d = _d2(paid)
            pend = orig - paid_d
            if pend <= Decimal("0.00"):
                continue
            bill_dt = date.fromisoformat(bill_dt_s)
            due_s = None if (idx % 20 == 19) else (bill_dt + timedelta(days=int(pay_days or 30))).isoformat()
            ap_total += pend
            ap_rows.append([party, bill_no, bill_dt_s, due_s, f"{pend:.2f}", f"{orig:.2f}", f"{paid_d:.2f}", "Invoice"])

        # Trial Balance (from accounts + journal_lines)
        tb_sql = """
            SELECT a.code, a.name, a.type, a.subtype,
                   COALESCE(SUM(jl.debit), 0) AS tot_dr,
                   COALESCE(SUM(jl.credit), 0) AS tot_cr
              FROM accounts a
              LEFT JOIN journal_lines jl ON jl.account_code = a.code
             WHERE a.subtype <> 'header'
             GROUP BY a.code, a.name, a.type, a.subtype
            HAVING ABS(COALESCE(SUM(jl.debit), 0) - COALESCE(SUM(jl.credit), 0)) > 0.005
             ORDER BY a.code ASC
        """
        tb_rows = []
        for code, name, atype, subtype, tot_dr, tot_cr in con.execute(tb_sql):
            net = _d2(tot_dr) - _d2(tot_cr)
            dr = net if net > Decimal("0.00") else Decimal("0.00")
            cr = (-net) if net < Decimal("0.00") else Decimal("0.00")
            tb_rows.append([code, name, atype, subtype, f"{dr:.2f}", f"{cr:.2f}"])

        con.close()
    finally:
        tmp_path.unlink(missing_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    for row in [
        ["Company ID", company_id],
        ["Company Name", company_name],
        ["As of date", as_of.isoformat()],
        ["Financial year start", fy_start.isoformat()],
        ["Currency", "INR"],
        ["Cash and bank balance", f"{cash_and_bank:.2f}"],
        ["Income FYTD", f"{income_fytd:.2f}"],
        ["Expense FYTD", f"{expense_fytd:.2f}"],
        ["GST payable", f"{gst_payable:.2f}"],
        ["GST registration type", "Regular"],
        ["Receivables control total", f"{ar_total:.2f}"],
        ["Payables control total", f"{ap_total:.2f}"],
    ]:
        ws.append(row)

    hdr = ["Party", "Bill no", "Bill date", "Due date", "Pending amount", "Original amount", "Paid amount", "Transaction type"]
    ar_ws = wb.create_sheet("Receivables")
    ar_ws.append(hdr)
    for r in ar_rows:
        ar_ws.append(r)

    ap_ws = wb.create_sheet("Payables")
    ap_ws.append(hdr)
    for r in ap_rows:
        ap_ws.append(r)

    if tb_rows:
        tb_ws = wb.create_sheet("TrialBalance")
        tb_ws.append(["Account Code", "Account Name", "Account Type", "Subtype", "Debit", "Credit"])
        for r in tb_rows:
            tb_ws.append(r)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wb.save(out_xlsx)

    parsed = parse_financial_workbook(out_xlsx.read_bytes(), filename=out_xlsx.name)
    if parsed.status != "accepted":
        raise RuntimeError(f"Generated {out_xlsx.name} failed validation: {parsed.issues}")
    print(
        f"OK {out_xlsx.name}: status={parsed.status}, AR={len(ar_rows)} items (INR {ar_total:,.2f}), "
        f"AP={len(ap_rows)} items (INR {ap_total:,.2f}), Cash=INR {cash_and_bank:,.2f}"
    )


def main() -> None:
    for src_name, cid, cname in DEMO_FILES:
        src = SSDV_DEMO_DIR / src_name
        if not src.is_file():
            print(f"SKIP missing {src}")
            continue
        out_name = src_name.replace(".sqlite.gz", ".xlsx")
        convert_sqlite_gz_to_xlsx(src, OUT_DIR / out_name, cid, cname)


if __name__ == "__main__":
    main()
