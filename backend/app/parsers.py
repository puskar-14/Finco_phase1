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


_DATE_HEADER_TOKENS = (
    "date",
    "tx_date",
    "transaction date",
    "txn date",
    "tran date",
    "value date",
    "posting date",
    "posted date",
)
_DESC_HEADER_TOKENS = (
    "description",
    "narration",
    "memo",
    "details",
    "title",
    "particulars",
    "remarks",
    "remark",
    "summary",
    "payee",
    "merchant",
)
_AMT_HEADER_TOKENS = (
    "amount",
    "value",
    "amt",
    "debit",
    "credit",
    "withdrawal",
    "withdraw",
    "deposit",
    "paid out",
    "paid in",
)


_SUMMARY_SKIP_TOKENS = (
    "opening balance",
    "closing balance",
    "brought forward",
    "carried forward",
    "balance b/f",
    "balance c/f",
    "available balance",
    "statement total",
    "total debit",
    "total credit",
)


def _clean_cell(val) -> str:
    return " ".join(str(val if val is not None else "").split()).strip()


def _is_summary_desc(desc: str) -> bool:
    low = (desc or "").strip().lower()
    return any(tok in low for tok in _SUMMARY_SKIP_TOKENS)


def _header_score(cells: List[str]) -> int:
    """Score a candidate header row: >=2 = full tx table (date+desc+amount), 1 = partial, 0 = not header."""
    joined = [c.lower() for c in cells if c]
    if len(joined) < 3:
        return 0
    # Reject banner key:value metadata rows (e.g., "Statement Date: 01/04/2025")
    label_cells = [c for c in joined if ":" not in c and len(c) <= 45]
    if len(label_cells) < 3:
        return 0
    has_date = any(any(tok in c for tok in _DATE_HEADER_TOKENS) for c in label_cells)
    has_amt = any(
        any(tok in c for tok in _AMT_HEADER_TOKENS) and "value dt" not in c and "value date" not in c
        for c in label_cells
    )
    has_desc = any(any(tok in c for tok in _DESC_HEADER_TOKENS) for c in label_cells)
    if has_date and has_amt and has_desc:
        bonus = 1 if any(k in " ".join(label_cells) for k in ("withdrawal", "deposit", "narration", "particulars", "remarks", "debit", "credit")) else 0
        return 2 + bonus
    if has_date and has_amt:
        return 1
    return 0


def _looks_like_header(cells: List[str]) -> bool:
    return _header_score(cells) > 0


def _detect_header_row(df: pd.DataFrame) -> pd.DataFrame:
    """Promote an embedded header row when a statement sheet has account/user banners above the table."""
    if df.empty:
        return df
    cols = [str(c) for c in df.columns]
    if _header_score(cols) >= 2:
        return df
    max_scan = min(80, len(df))
    best_idx = None
    best_score = _header_score(cols)
    for idx in range(max_scan):
        row_vals = [_clean_cell(v) for v in df.iloc[idx].tolist()]
        sc = _header_score(row_vals)
        if sc > best_score:
            best_score = sc
            best_idx = idx
            if sc >= 3:
                break
    if best_idx is not None:
        row_vals = [_clean_cell(v) for v in df.iloc[best_idx].tolist()]
        headers = [val if val else f"col_{i}" for i, val in enumerate(row_vals)]
        sliced = df.iloc[best_idx + 1 :].copy()
        sliced.columns = headers
        return sliced.reset_index(drop=True)
    return df


def parse_excel_statement(content: bytes, password: Optional[str] = None) -> pd.DataFrame:
    """Parse encrypted or unencrypted .xlsx / .xls files into a DataFrame across sheets."""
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

    sheets = pd.read_excel(stream, sheet_name=None)
    if not sheets:
        return pd.DataFrame()
    first_df = None
    for sheet_df in sheets.values():
        candidate = _detect_header_row(sheet_df)
        if first_df is None:
            first_df = candidate
        if not candidate.empty and _header_score([str(c) for c in candidate.columns]) >= 2:
            return candidate
    return first_df if first_df is not None else pd.DataFrame()


_LINE_DATE_PREFIX_RE = re.compile(
    r"^\s*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[\s-]+[A-Za-z]{3,9}[,\s-]+\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{2,4})\s+(.+?)\s*$"
)
_LINE_TRAILING_AMT_RE = re.compile(
    r"^(.+?)\s+([+-]?(?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?)\s*\(?(Dr|Cr|DR|CR|Debit|Credit)?\)?(?:\s+(?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?\s*\(?(?:Dr|Cr|DR|CR)?\)?)?\s*$"
)
_SPLIT_TWO_AMTS_RE = re.compile(
    r"^(.+?)\s+((?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?|-|NIL)\s+((?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?|-|NIL)(?:\s+(?:₹|Rs\.?|INR|\$)?\s*\d[\d,]*(?:\.\d{1,2})?)?\s*$"
)


def _to_float_clean(raw: str) -> float:
    cleaned = re.sub(r"(?:₹|Rs\.?|INR|\$|,|\s)", "", raw or "", flags=re.IGNORECASE)
    if not cleaned or cleaned in ("-", "nil", "n/a"):
        return 0.0
    return float(cleaned)


def _expand_multiline_table_row(row: List[str]) -> List[List[str]]:
    """Expand merged multi-line PDF cells when each column splits into the same number of lines."""
    split_cols = [[p.strip() for p in str(c or "").splitlines() if p.strip()] for c in row]
    lengths = [len(parts) for parts in split_cols if parts]
    if not lengths or max(lengths) <= 1:
        return [[_clean_cell(c) for c in row]]
    max_len = max(lengths)
    # Only expand when multiple columns contain aligned multi-line entries (common in Indian bank PDFs)
    multi_cols = sum(1 for ln in lengths if ln == max_len)
    if multi_cols >= 2 and max_len >= 2:
        expanded = []
        for idx in range(max_len):
            expanded.append([parts[idx] if idx < len(parts) else (parts[0] if len(parts) == 1 else "") for parts in split_cols])
        return expanded
    return [[_clean_cell(c) for c in row]]


def _extract_tables_from_pdf(pdf) -> Optional[pd.DataFrame]:
    header: Optional[List[str]] = None
    header_score = 0
    data_rows: List[List[str]] = []

    for page in pdf.pages:
        tables = page.extract_tables() or []
        for tbl in tables:
            for raw_row in tbl:
                if not raw_row:
                    continue
                for row in _expand_multiline_table_row(raw_row):
                    if not any(row):
                        continue
                    sc = _header_score(row)
                    if header is None or (sc > header_score and sc == 2):
                        if sc > 0:
                            header = [c if c else f"col_{i}" for i, c in enumerate(row)]
                            header_score = sc
                            data_rows = []
                            continue
                        if header is None:
                            continue
                    # Skip repeated page-break header rows
                    if [c.lower() for c in row[: len(header)]] == [h.lower() for h in header]:
                        continue
                    if any(_is_summary_desc(c) for c in row):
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
    all_lines: List[str] = []
    for page in pdf.pages:
        text = page.extract_text() or ""
        for line in text.splitlines():
            line_clean = " ".join(line.split()).strip()
            if line_clean:
                all_lines.append(line_clean)

    i = 0
    while i < len(all_lines):
        line_clean = all_lines[i]
        m_date = _LINE_DATE_PREFIX_RE.match(line_clean)
        if not m_date:
            i += 1
            continue
        dt_str, rest = m_date.group(1), m_date.group(2)

        # Join up to 2 continuation lines if bank wrapped description & amount onto following lines
        j = i + 1
        while (
            not _SPLIT_TWO_AMTS_RE.match(rest)
            and not _LINE_TRAILING_AMT_RE.match(rest)
            and j < len(all_lines)
            and j <= i + 2
            and not _LINE_DATE_PREFIX_RE.match(all_lines[j])
        ):
            rest = f"{rest} {all_lines[j]}"
            j += 1

        # Prefer split Withdraw/Deposit pattern when a '-'/'NIL' placeholder or two distinct columns appear
        m_split = _SPLIT_TWO_AMTS_RE.match(rest)
        if m_split and (m_split.group(2).lower() in ("-", "nil") or m_split.group(3).lower() in ("-", "nil")):
            desc = m_split.group(1).strip()
            dr_val = _to_float_clean(m_split.group(2))
            cr_val = _to_float_clean(m_split.group(3))
            if desc and (dr_val > 0 or cr_val > 0) and not _is_summary_desc(desc):
                records.append(
                    {
                        "date": dt_str,
                        "description": desc,
                        "amount": cr_val if cr_val > 0 else dr_val,
                        "type": "credit" if cr_val > 0 else "debit",
                    }
                )
                i = j
                continue

        m_amt = _LINE_TRAILING_AMT_RE.match(rest)
        if m_amt:
            desc = m_amt.group(1).strip()
            raw_amt = m_amt.group(2)
            drcr = (m_amt.group(3) or "").strip().lower()
            try:
                amt_val = _to_float_clean(raw_amt)
            except ValueError:
                amt_val = 0.0
            if desc and amt_val != 0 and not _is_summary_desc(desc):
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
                i = j
                continue

        if m_split:
            desc = m_split.group(1).strip()
            dr_val = _to_float_clean(m_split.group(2))
            cr_val = _to_float_clean(m_split.group(3))
            if desc and (dr_val > 0 or cr_val > 0) and not _is_summary_desc(desc):
                records.append(
                    {
                        "date": dt_str,
                        "description": desc,
                        "amount": cr_val if cr_val > 0 else dr_val,
                        "type": "credit" if cr_val > 0 else "debit",
                    }
                )
                i = j
                continue

        i += 1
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
        df_lines = _extract_lines_from_pdf(pdf)
        if df_table is not None and not df_table.empty:
            # Prefer text-line extraction if table extraction yielded far fewer rows than actual text lines
            if not df_lines.empty and len(df_lines) > len(df_table) * 2:
                return df_lines
            return df_table
        if not df_lines.empty:
            return df_lines

    raise ValueError(
        "Could not extract transaction rows from this PDF. Ensure it has selectable text or tables (scanned image-only PDFs are not supported)."
    )


def parse_csv_statement(content: bytes) -> pd.DataFrame:
    """Parse CSV statements, skipping any account-holder metadata banner rows above the table header."""
    import csv as csv_mod

    try:
        df = pd.read_csv(io.BytesIO(content))
        return _detect_header_row(df)
    except Exception:
        text = content.decode("utf-8-sig", errors="replace")
        lines = text.splitlines()
        best_idx = None
        best_score = 0
        for idx, line in enumerate(lines[:40]):
            try:
                cells = next(csv_mod.reader([line]))
            except Exception:
                continue
            sc = _header_score([_clean_cell(c) for c in cells])
            if sc > best_score:
                best_score = sc
                best_idx = idx
                if sc == 2:
                    break
        if best_idx is not None:
            sliced = "\n".join(lines[best_idx:])
            return pd.read_csv(io.StringIO(sliced))
        raise


def parse_statement_file(
    filename: str, content: bytes, password: Optional[str] = None
) -> pd.DataFrame:
    """Dispatch CSV, Excel (.xlsx/.xls), PDF (.pdf), or JSON uploads to the right parser."""
    lower = (filename or "").lower()
    if lower.endswith(".csv"):
        return parse_csv_statement(content)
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
