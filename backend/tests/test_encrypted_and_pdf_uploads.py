import io
import pandas as pd
import msoffcrypto
from fastapi.testclient import TestClient
from pdfminer.pdfdocument import PDFPasswordIncorrect

from app import parsers
from app.main import app


def _login_user(client: TestClient) -> dict:
    res = client.post(
        "/api/auth/login",
        json={"email": "user@finai.local", "password": "user123"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _make_xlsx_bytes(rows: list, password: str = "") -> bytes:
    plain_buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(plain_buf, index=False)
    plain_buf.seek(0)
    if not password:
        return plain_buf.getvalue()
    enc_buf = io.BytesIO()
    office = msoffcrypto.OfficeFile(plain_buf)
    office.encrypt(password, enc_buf)
    return enc_buf.getvalue()


def _make_simple_pdf_bytes(lines: list[str]) -> bytes:
    """Create a valid minimal PDF 1.4 with selectable text lines (no external writer needed)."""
    content_ops = ["BT", "/F1 10 Tf", "50 750 Td", "14 TL"]
    for i, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if i == 0:
            content_ops.append(f"({escaped}) Tj")
        else:
            content_ops.append(f"T* ({escaped}) Tj")
    content_ops.append("ET")
    stream_bytes = "\n".join(content_ops).encode("latin-1")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
        + stream_bytes
        + b"\nendstream\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def test_unencrypted_and_password_protected_excel_uploads():
    with TestClient(app) as client:
        headers = _login_user(client)
        assert client.delete("/api/transactions/reset/all", headers=headers).status_code == 200

        # 1. Unencrypted Excel opens & imports directly without password prompt
        plain_xlsx = _make_xlsx_bytes(
            [
                {"date": "2026-02-01", "description": "Salary Credit", "amount": 45000.0, "type": "credit"},
                {"date": "2026-02-03", "description": "Swiggy Order", "amount": 380.0, "type": "debit"},
            ]
        )
        r_plain = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={"file": ("plain_stmt.xlsx", plain_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_plain.status_code == 200
        assert r_plain.json()["total_processed"] == 2

        # 2. Password-protected Excel prompts when password missing, rejects wrong password, unlocks with right one
        enc_xlsx = _make_xlsx_bytes(
            [
                {"date": "2026-02-05", "description": "Metro Card Recharge", "amount": 500.0, "type": "debit"},
                {"date": "2026-02-06", "description": "Apollo Pharmacy", "amount": 250.0, "type": "debit"},
            ],
            password="bankpass123",
        )
        r_missing = client.post(
            "/api/transactions/upload?mode=merge",
            headers=headers,
            files={"file": ("locked_stmt.xlsx", enc_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_missing.status_code == 200
        assert r_missing.json()["status"] == "password_required"
        assert r_missing.json()["reason"] == "missing_password"

        r_wrong = client.post(
            "/api/transactions/upload?mode=merge",
            headers=headers,
            data={"password": "wrongpass"},
            files={"file": ("locked_stmt.xlsx", enc_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_wrong.status_code == 200
        assert r_wrong.json()["status"] == "password_required"
        assert r_wrong.json()["reason"] == "wrong_password"

        r_ok = client.post(
            "/api/transactions/upload?mode=merge",
            headers=headers,
            data={"password": "bankpass123"},
            files={"file": ("locked_stmt.xlsx", enc_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["total_processed"] == 2


def test_pdf_statement_direct_and_password_prompt(monkeypatch):
    with TestClient(app) as client:
        headers = _login_user(client)
        assert client.delete("/api/transactions/reset/all", headers=headers).status_code == 200

        # 1. Standard unencrypted PDF statement opens directly
        pdf_bytes = _make_simple_pdf_bytes(
            [
                "Bank Statement Summary",
                "2026-02-01 Monthly Salary Credit 50000.00 Cr",
                "2026-02-04 Zomato Dinner 420.50 Dr",
                "2026-02-07 Uber Auto Ride 165.00 Dr",
            ]
        )
        r_pdf = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={"file": ("bank_stmt.pdf", pdf_bytes, "application/pdf")},
        )
        assert r_pdf.status_code == 200
        assert r_pdf.json()["total_processed"] == 3

        # 2. Encrypted PDF triggers missing_password -> wrong_password -> unlocks cleanly
        real_open = parsers.pdfplumber.open

        def fake_pdf_open(stream, password=""):
            if password == "":
                raise PDFPasswordIncorrect("Missing password")
            if password != "pdfsecret":
                raise PDFPasswordIncorrect("Wrong password")
            return real_open(io.BytesIO(pdf_bytes))

        monkeypatch.setattr(parsers.pdfplumber, "open", fake_pdf_open)

        r_missing = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={"file": ("locked_bank.pdf", pdf_bytes, "application/pdf")},
        )
        assert r_missing.status_code == 200
        assert r_missing.json()["status"] == "password_required"
        assert r_missing.json()["reason"] == "missing_password"

        r_wrong = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            data={"password": "nope"},
            files={"file": ("locked_bank.pdf", pdf_bytes, "application/pdf")},
        )
        assert r_wrong.status_code == 200
        assert r_wrong.json()["status"] == "password_required"
        assert r_wrong.json()["reason"] == "wrong_password"

        r_ok = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            data={"password": "pdfsecret"},
            files={"file": ("locked_bank.pdf", pdf_bytes, "application/pdf")},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["total_processed"] == 3


def test_statements_with_account_holder_metadata_banners():
    with TestClient(app) as client:
        headers = _login_user(client)

        # 1. Bank CSV with Account Name, Account No, Branch, Statement Date above the real header
        banner_csv = (
            "Account Holder Name,Puskar Kumar Prasad\n"
            "Account Number,XXXX-XXXX-4321\n"
            "Branch,Bhubaneswar Main\n"
            "Statement Date,2026-03-01 to 2026-03-31\n"
            "\n"
            "Txn Date,Narration,Debit,Credit\n"
            "2026-03-01,Opening Balance,0,25000\n"
            "2026-03-02,Swiggy Lunch Order,310,0\n"
            "2026-03-05,Salary Deposit,0,50000\n"
        ).encode("utf-8")
        r_csv = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={"file": ("hdfc_banner.csv", banner_csv, "text/csv")},
        )
        assert r_csv.status_code == 200
        assert r_csv.json()["total_processed"] == 2

        # 2. Bank Excel with 6 metadata rows above Date/Description/Debit/Credit
        raw_df = pd.DataFrame(
            [
                ["Customer Name", "Puskar Prasad", None, None],
                ["Account No", "9876543210", None, None],
                ["IFSC", "HDFC0001234", "Statement Date", "2026-03-31"],
                [None, None, None, None],
                ["Txn Date", "Particulars", "Withdrawal", "Deposit"],
                ["2026-03-10", "Metro Rail Pass", 400.0, 0.0],
                ["2026-03-12", "Employer Payroll", 0.0, 48000.0],
            ]
        )
        xl_buf = io.BytesIO()
        raw_df.to_excel(xl_buf, index=False, header=False)
        r_xl = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={
                "file": (
                    "bank_banner.xlsx",
                    xl_buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert r_xl.status_code == 200
        assert r_xl.json()["total_processed"] == 2

        # 3. PDF with account holder info + Opening/Closing Balance + transactions
        pdf_banner = _make_simple_pdf_bytes(
            [
                "Account Holder: Puskar Kumar Prasad",
                "Account Number: 000012345678  Branch: MG Road",
                "Statement Period: 01-03-2026 to 31-03-2026",
                "2026-03-01 Opening Balance 15000.00 Cr",
                "2026-03-04 IRCTC Train Ticket 1250.00 Dr",
                "2026-03-08 Company Salary 55000.00 Cr",
                "2026-03-31 Closing Balance 68750.00 Cr",
            ]
        )
        r_pdf = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={"file": ("sbi_banner.pdf", pdf_banner, "application/pdf")},
        )
        assert r_pdf.status_code == 200
        assert r_pdf.json()["total_processed"] == 2


def test_real_indian_bank_remarks_withdraw_deposit_schema():
    """Matches real bank exports with Transaction Date, Remarks, Ref. No., Cheque No., Withdraw, Deposit, Closing Balance."""
    with TestClient(app) as client:
        headers = _login_user(client)

        bank_xlsx = _make_xlsx_bytes(
            [
                {
                    "Transaction Date": "04/04/2025",
                    "Remarks": "UPI/CR/546024247334/Ms Sweeta Rani/IDIB/7829409104",
                    "Ref. No.": "S38289118",
                    "Cheque No.": "-",
                    "Withdraw": "-",
                    "Deposit": "20.00",
                    "Closing Balance": "22.70",
                },
                {
                    "Transaction Date": "04/04/2025",
                    "Remarks": "UPI/DR/546059149111/SPORTA TECHNOLOGIES PRIVATE LI",
                    "Ref. No.": "S38297700",
                    "Cheque No.": "-",
                    "Withdraw": "13.00",
                    "Deposit": "-",
                    "Closing Balance": "9.70",
                },
                {
                    "Transaction Date": "11/04/2025",
                    "Remarks": "UPI/DR/510135132174/MEDPLUS KHARAGPUR KAUSHALYA/HD",
                    "Ref. No.": "S59126166",
                    "Cheque No.": "-",
                    "Withdraw": "1,206.00",
                    "Deposit": "-",
                    "Closing Balance": "4.70",
                },
                {
                    "Transaction Date": "17/04/2025",
                    "Remarks": "NEFT/IDFBH25107583687/RAZORPAYX ESCROW ACCOUNT",
                    "Ref. No.": "S77524056",
                    "Cheque No.": "-",
                    "Withdraw": "-",
                    "Deposit": "1,424.70",
                    "Closing Balance": "1,431.40",
                },
            ]
        )

        res = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={
                "file": (
                    "indian_bank_export.xlsx",
                    bank_xlsx,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["total_processed"] == 4

        txs = client.get("/api/transactions", headers=headers).json()["items"]
        debits = [t for t in txs if t["tx_type"] == "debit"]
        credits = [t for t in txs if t["tx_type"] == "credit"]
        assert sorted(t["amount"] for t in debits) == [13.0, 1206.0]
        assert sorted(t["amount"] for t in credits) == [20.0, 1424.7]
        assert any(t["tx_date"] == "2025-04-17" for t in credits)


def test_value_date_column_and_indian_pdf_formats_upload():
    with TestClient(app) as client:
        headers = _login_user(client)
        assert client.delete("/api/transactions/reset/all", headers=headers).status_code == 200

        # 1. Statement containing BOTH Txn Date and Value Date (Value Date must not be picked as 'value' amount col)
        bank_xlsx = _make_xlsx_bytes(
            [
                {
                    "Txn Date": "04/04/2025",
                    "Value Date": "04/04/2025",
                    "Description": "UPI/DR/509804/KukuFM",
                    "Ref No": "S49460750",
                    "Debit": "2.00",
                    "Credit": "-",
                    "Balance": "7.70",
                },
                {
                    "Txn Date": "11/04/2025",
                    "Value Date": "11/04/2025",
                    "Description": "SALARY CREDIT",
                    "Ref No": "S59122432",
                    "Debit": "-",
                    "Credit": "25,000.00",
                    "Balance": "25,007.70",
                },
            ]
        )
        r1 = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={
                "file": (
                    "sbi_value_date.xlsx",
                    bank_xlsx,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert r1.status_code == 200
        assert r1.json()["total_processed"] == 2

        # 2. PDF with DD-Mon-YYYY dates, wrapped multiline description, split Withdraw/Deposit '-', and (Dr)/(Cr)
        pdf_bytes = _make_simple_pdf_bytes(
            [
                "Account Statement",
                "04-Apr-2025 Ms Sweeta Rani - 20.00 22.70",
                "08-Apr-2025 UPI/DR/509804/KukuFM",
                "YESB/002261100000025 199.00 - 15.00",
                "11-Apr-2025 Swiggy Instamart Rs. 450.50 (Dr)",
            ]
        )
        r2 = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={"file": ("hdfc_statement.pdf", pdf_bytes, "application/pdf")},
        )
        assert r2.status_code == 200
        assert r2.json()["total_processed"] == 3
        items = r2.json()["transactions"]
        credits = [t for t in items if t["tx_type"] == "credit"]
        debits = [t for t in items if t["tx_type"] == "debit"]
        assert [t["amount"] for t in credits] == [20.0]
        assert sorted(t["amount"] for t in debits) == [199.0, 450.5]


def test_hdfc_multisheet_value_dt_and_banner_excel_upload():
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as writer:
        # Sheet 0: Account overview banner (no transaction table)
        pd.DataFrame(
            [
                ["Account Holder", "Puskar"],
                ["Account Number", "XXXX1234"],
                ["Statement Period", "Apr 2025"],
            ]
        ).to_excel(writer, sheet_name="Summary", index=False, header=False)

        # Sheet 1: Real HDFC-style layout with metadata, Value Dt, separator row, and Withdrawal Amt. / Deposit Amt.
        pd.DataFrame(
            [
                ["Statement Date: 01/05/2025", "Customer Details", "Account Value: 50000", None, None, None, None],
                ["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"],
                ["********", "************************", "****", "********", "****", "****", "****"],
                ["04/04/25", "UPI-SWIGGY-12345", "S38297700", "04/04/25", "320.00", None, "9680.00"],
                ["10/04/25", "NEFT CR-SALARY", "S55948495", "10/04/25", None, "42,500.00", "52180.00"],
            ]
        ).to_excel(writer, sheet_name="Transactions", index=False, header=False)

    with TestClient(app) as client:
        headers = _login_user(client)
        assert client.delete("/api/transactions/reset/all", headers=headers).status_code == 200
        res = client.post(
            "/api/transactions/upload?mode=replace",
            headers=headers,
            files={
                "file": (
                    "hdfc_multisheet.xlsx",
                    buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert res.status_code == 200
        assert res.json()["total_processed"] == 2
        txs = res.json()["transactions"]
        assert any(t["tx_type"] == "debit" and t["amount"] == 320.0 and t["tx_date"] == "2025-04-04" for t in txs)
        assert any(t["tx_type"] == "credit" and t["amount"] == 42500.0 and t["tx_date"] == "2025-04-10" for t in txs)
