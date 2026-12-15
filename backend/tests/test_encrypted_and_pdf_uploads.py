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
