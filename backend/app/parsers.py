import io
import json
import re
from typing import List, Optional

import msoffcrypto
import pandas as pd
import pdfplumber
from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect


class FilePasswordRequiredError(Exception):
    """Raised when an Excel or PDF statement needs a password or got an invalid password."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason  # "missing_password" | "wrong_password"
        self.message = message


_DATE_HEADER_TOKENS = ("date", "tx_date", "transaction date", "value date", "posted date")
_DESC_HEADER_TOKENS = ("description", "narration", "memo", "details", "title", "particulars", "remarks")
_AMT_HEADER_TOKENS = ("amount", "value", "amt", "debit", "credit", "withdrawal", "deposit")


def _clean_cell(val) -> str:
    return " ".join(str(val if val is not None else "").split()).strip()


def _looks_like_header(cells: List[str]) -> bool:
    joined = [c.lower() for c in cells if c]
    if len(joined) < 3:
        return False
    has_date = any(any(tok in c for tok in _DATE_HEADER_TOKENS) for c in joined)
    has_amt = any(any(tok in c for tok in _AMT_HEADER_TOKENS) for c in joined)
    has_desc = any(any(tok in c for tok in _DESC_HEADER_TOKENS) for c in joined)
    return has_date and (has_amt or has_desc)


def _detect_header_row(df: pd.DataFrame) -> pd.DataFrame:
    """Promote an embedded header row when a bank Excel sheet has title banners above the table."""
    if df.empty:
        return df
    cols = [str(c) for c in df.columns]
    if _looks_like_header(cols):
        return df
    max_scan = min(15, len(df))
    for idx in range(max_scan):
        row_vals = [_clean_cell(v) for v in df.iloc[idx].tolist()]
        if _looks_like_header(row_vals):
            headers = [val if val else f"col_{i}" for i, val in enumerate(row_vals)]
            sliced = df.iloc[idx + 1 :].copy()
            sliced.columns = headers
            return sliced.reset_index(drop=True)
    return df


def parse_excel_statement(content: bytes, password: Optional[str] = None) -> pd.DataFrame:
    """Parse encrypted or unencrypted .xlsx / .xls files into a DataFrame."""
    stream = io.BytesIO(content)
    try:
        office_file = msoffcrypto.OfficeFile(stream)
        is_enc = office_file.is_encrypted()
    except Exception:
        is_enc = False

    if is_enc:
        if password is None or password == "":
            raise FilePasswordRequiredError(
                "missing_password",
                "This Excel statement is password-protected. Please enter its password.",
            )
        decrypted = io.BytesIO()
        try:
            office_file.load_key(password=password)
            office_file.decrypt(decrypted)
            decrypted.seek(0)
            stream = decrypted
        except Exception:
            raise FilePasswordRequiredError(
                "wrong_password",
                "Incorrect password for this Excel file. Please try again.",
            )
    else:
        stream.seek(0)

    df = pd.read_excel(stream)
    return _detect_header_row(df)


_LINE_DATE_PREFIX_RE = re.compile(
    r"^\s*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}\s+[A-Za-z]{3}\s+\d{2,4})\s+(.+?)\s*$"
)
_LINE_TRAILING_AMT_RE = re.compile(
    r"^(.+?)\s+([+-]?(?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?)\s*(Dr|Cr|DR|CR|Debit|Credit)?(?:\s+(?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?\s*(?:Dr|Cr|DR|CR)?)?\s*$"
)
_SPLIT_TWO_AMTS_RE = re.compile(
    r"^(.+?)\s+((?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?|-)\s+((?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?|-)(?:\s+(?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?)?\s*$"
)


def _to_float_clean(raw: str) -> float:
    cleaned = re.sub(r"(?:₹|Rs\.?|INR|\$|,|\s)", "", raw or "", flags=re.IGNORECASE)
    if not cleaned or cleaned == "-":
        return 0.0
    return float(cleaned)


def _extract_tables_from_pdf(pdf) -> Optional[pd.DataFrame]:
    header: Optional[List[str]] = None
    data_rows: List[List[str]] = []

    for page in pdf.pages:
        tables = page.extract_tables() or []
        for tbl in tables:
            for raw_row in tbl:
                if not raw_row:
                    continue
                row = [_clean_cell(c) for c in raw_row]
                if not any(row):
                    continue
                if header is None:
                    if _looks_like_header(row):
                        header = [c if c else f"col_{i}" for i, c in enumerate(row)]
                    continue
                # Skip repeated page-break header rows
                if [c.lower() for c in row[: len(header)]] == [h.lower() for h in header]:
                    continue
                if len(row) < len(header):
                    row = row + [""] * (len(header) - len(row))
                elif len(row) > len(header):
                    row = row[: len(header)]
                data_rows.append(row)

    if header and data_rows:
        return pd.DataFrame(data_rows, columns=header)
    return None


def _extract_lines_from_pdf(pdf) -> pd.DataFrame:
    records: List[dict] = []
    for page in pdf.pages:
        text = page.extract_text() or ""
        for line in text.splitlines():
            line_clean = " ".join(line.split()).strip()
            if not line_clean:
                continue
            m_date = _LINE_DATE_PREFIX_RE.match(line_clean)
            if not m_date:
                continue
            dt_str, rest = m_date.group(1), m_date.group(2)

            m_amt = _LINE_TRAILING_AMT_RE.match(rest)
            if m_amt:
                desc = m_amt.group(1).strip()
                raw_amt = m_amt.group(2)
                drcr = (m_amt.group(3) or "").strip().lower()
                try:
                    amt_val = _to_float_clean(raw_amt)
                except ValueError:
                    amt_val = 0.0
                if desc and amt_val != 0:
                    if drcr in ("cr", "credit"):
                        tx_type = "credit"
                    elif drcr in ("dr", "debit") or raw_amt.strip().startswith("-"):
                        tx_type = "debit"
                    else:
                        tx_type = (
                            "credit"
                            if any(
                                k in desc.lower()
                                for k in ("salary", "payroll", "dividend", "refund", "credit", "deposit")
                            )
                            else "debit"
                        )
                    records.append(
                        {
                            "date": dt_str,
                            "description": desc,
                            "amount": abs(amt_val),
                            "type": tx_type,
                        }
                    )
                    continue

            m_split = _SPLIT_TWO_AMTS_RE.match(rest)
            if m_split:
                desc = m_split.group(1).strip()
                dr_val = _to_float_clean(m_split.group(2))
                cr_val = _to_float_clean(m_split.group(3))
                if desc and (dr_val > 0 or cr_val > 0):
                    records.append(
                        {
                            "date": dt_str,
                            "description": desc,
                            "debit": dr_val,
                            "credit": cr_val,
                        }
                    )
    return pd.DataFrame(records)


def parse_pdf_statement(content: bytes, password: Optional[str] = None) -> pd.DataFrame:
    """Parse encrypted or unencrypted bank PDF files into a DataFrame."""
    try:
        pdf_ctx = pdfplumber.open(io.BytesIO(content), password=password or "")
    except (PDFPasswordIncorrect, PDFEncryptionError):
        if password is None or password == "":
            raise FilePasswordRequiredError(
                "missing_password",
                "This PDF statement is password-protected. Please enter its password.",
            )
        raise FilePasswordRequiredError(
            "wrong_password",
            "Incorrect password for this PDF file. Please try again.",
        )
    except Exception as exc:
        msg = str(exc).lower()
        if "password" in msg or "encrypt" in msg:
            if not password:
                raise FilePasswordRequiredError(
                    "missing_password",
                    "This PDF statement is password-protected. Please enter its password.",
                )
            raise FilePasswordRequiredError(
                "wrong_password",
                "Incorrect password for this PDF file. Please try again.",
            )
        raise

    with pdf_ctx as pdf:
        df_table = _extract_tables_from_pdf(pdf)
        if df_table is not None and not df_table.empty:
            return df_table
        df_lines = _extract_lines_from_pdf(pdf)
        if not df_lines.empty:
            return df_lines

    raise ValueError(
        "Could not extract transaction rows from this PDF. Ensure it has selectable text or tables (scanned image-only PDFs are not supported)."
    )


def parse_statement_file(
    filename: str, content: bytes, password: Optional[str] = None
) -> pd.DataFrame:
    """Dispatch CSV, Excel (.xlsx/.xls), PDF (.pdf), or JSON uploads to the right parser."""
    lower = (filename or "").lower()
    if lower.endswith(".csv"):
        return pd.read_csv(io.BytesIO(content))
    if lower.endswith(".xlsx") or lower.endswith(".xls"):
        return parse_excel_statement(content, password=password)
    if lower.endswith(".pdf"):
        return parse_pdf_statement(content, password=password)
    if lower.endswith(".json"):
        data = json.loads(content.decode("utf-8"))
        if isinstance(data, dict) and "transactions" in data:
            data = data["transactions"]
        return pd.DataFrame(data)
    raise ValueError(
        "Unsupported file type. Please upload CSV, Excel (.xlsx/.xls), PDF, or JSON."
    )
