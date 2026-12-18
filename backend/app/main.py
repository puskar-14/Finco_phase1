import csv
import io
import json
import math
import os
import sqlite3
import tempfile
import threading
import time
from collections import Counter
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

import pandas as pd
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from .analytics import (
    _compute_monthly_averages,
    _single_pass_aggregate,
    build_analytics_dashboard,
    compute_ai_finance_score,
    compute_goal_breakdown,
    compute_loan_recommendation,
    resolve_goal_duration_months,
)
from .chatbot import (
    ALLOWED_GEMINI_MODELS,
    DEFAULT_GEMINI_MODEL,
    generate_chat_response,
    get_gemini_api_key,
)
from .auth import (
    create_2fa_challenge_token,
    create_access_token,
    create_signup_challenge_token,
    decode_2fa_challenge_token,
    decode_signup_challenge_token,
    generate_otp_code,
    generate_recovery_code,
    get_current_user,
    get_optional_current_user,
    hash_password,
    is_admin_role,
    is_super_admin_role,
    require_admin,
    require_super_admin,
    send_email_otp,
    verify_google_id_token,
    verify_password,
)
from .database import (
    BASE_DIR,
    DATA_DIR,
    IS_SQLITE,
    Category,
    ChatMessage,
    GoalLedgerEntry,
    GoalPaymentRequest,
    MLModelMetadata,
    Notification,
    SavingsGoal,
    SessionLocal,
    SupportInquiry,
    Transaction,
    TransactionBackupSnapshot,
    UploadBatch,
    User,
    VendorRule,
    get_db,
    init_db,
    utcnow,
)
from .ml_classifier import (
    classifier,
    compile_vendor_rules,
    extract_vendor_signatures,
    match_vendor_rule,
    sync_model_metadata,
)
from .payments import (
    UPI_ID_RE,
    build_upi_payment_uri,
    cancel_razorpay_subscription,
    create_razorpay_order,
    create_razorpay_subscription_mandate,
    get_platform_upi_config,
    get_razorpay_credentials,
    razorpay_mode_label,
    verify_razorpay_hmac,
)
from .parsers import FilePasswordRequiredError, parse_statement_file
from .seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="FinAI - Intelligent Transaction Classifier & Loan Advisor",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------- Pydantic Schemas --------------------

class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3)
    full_name: str = Field(..., min_length=2)
    password: str = Field(..., min_length=4)
    role: str = Field(default="user")
    challenge_token: str = Field(default="")
    code: str = Field(default="")


class SignupOtpVerifyRequest(BaseModel):
    challenge_token: str = Field(..., min_length=10)
    code: str = Field(..., min_length=4, max_length=12)


class LoginRequest(BaseModel):
    email: str
    password: str


class TwoFactorEmailRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)


class TwoFactorCodeRequest(BaseModel):
    code: str = Field(..., min_length=4, max_length=12)


class TwoFactorLoginVerifyRequest(BaseModel):
    challenge_token: str = Field(..., min_length=10)
    code: str = Field(..., min_length=4, max_length=12)


class TwoFactorChallengeTokenRequest(BaseModel):
    challenge_token: str = Field(..., min_length=10)


class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=20)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    monthly_income_override: Optional[float] = None
    existing_monthly_emi: Optional[float] = None
    savings_upi_id: Optional[str] = None
    savings_upi_name: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=4, max_length=128)
    logout_other_devices: bool = True


class ResetPasswordRecoveryRequest(BaseModel):
    email: str = Field(..., min_length=3)
    recovery_code: str = Field(..., min_length=6)
    new_password: str = Field(..., min_length=4, max_length=128)


class ResetPasswordOtpRequest(BaseModel):
    email: str = Field(..., min_length=3)


class ResetPasswordOtpVerifyRequest(BaseModel):
    email: str = Field(..., min_length=3)
    code: str = Field(..., min_length=4, max_length=12)
    new_password: str = Field(..., min_length=4, max_length=128)


class ManualTransactionRequest(BaseModel):
    tx_date: date
    tx_time: str = Field(default="")
    description: str = Field(..., min_length=1)
    amount: float = Field(..., gt=0)
    tx_type: str = Field(default="debit")
    merchant: str = Field(default="")


class ClassifyTransactionRequest(BaseModel):
    category: str = Field(..., min_length=1)
    user_notes: Optional[str] = ""
    apply_to_all: bool = True


class BulkClassifyItem(BaseModel):
    id: int
    category: str
    user_notes: Optional[str] = ""


class BulkClassifyRequest(BaseModel):
    items: List[BulkClassifyItem]


class LoanSimulateRequest(BaseModel):
    tenure_months: int = Field(default=36, ge=6, le=360)
    annual_interest_rate: float = Field(default=10.5, ge=0.5, le=40.0)
    desired_loan_amount: Optional[float] = Field(default=None, ge=0)
    desired_savings_while_loan: Optional[float] = Field(default=None, ge=0)
    monthly_income_override: Optional[float] = Field(default=None, ge=0)
    existing_monthly_emi: Optional[float] = Field(default=None, ge=0)
    currency: str = Field(default="$")


class CategoryCreateRequest(BaseModel):
    name: str = Field(..., min_length=1)
    description: str = ""
    keywords: str = ""
    is_essential: bool = False
    color: str = "#6366f1"


class CategoryUpdateRequest(BaseModel):
    description: Optional[str] = None
    keywords: Optional[str] = None
    is_essential: Optional[bool] = None
    color: Optional[str] = None


class RetrainRequest(BaseModel):
    confidence_threshold: Optional[float] = Field(default=None, ge=0.1, le=0.95)
    reclassify_existing: bool = True


class UserRoleUpdateRequest(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None


class SuperAdminCreateUserRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(default="admin", pattern="^(admin|user)$")


class GoalPreviewRequest(BaseModel):
    title: str = Field(default="Savings Goal", min_length=1, max_length=120)
    target_amount: float = Field(..., gt=0)
    current_amount: float = Field(default=0.0, ge=0)
    period_type: str = Field(default="yearly")  # monthly, quarterly, yearly, custom
    duration_months: Optional[int] = Field(default=None, ge=1, le=240)
    target_date: Optional[date] = None
    funding_mode: str = Field(default="piggybank")  # auto_deduct, piggybank
    deduction_day: Optional[int] = Field(default=None, ge=1, le=28)
    auto_deduct_amount: Optional[float] = Field(default=None, ge=0)
    lock_policy: str = Field(default="emergency_flexible")  # emergency_flexible, locked
    currency: str = Field(default="$")


class GoalCreateRequest(GoalPreviewRequest):
    auto_deduct_authorized: bool = False
    deduct_first_installment_now: bool = False


class GoalUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    funding_mode: Optional[str] = None
    deduction_day: Optional[int] = Field(default=None, ge=1, le=28)
    auto_deduct_authorized: Optional[bool] = None
    auto_deduct_amount: Optional[float] = Field(default=None, ge=0)
    lock_policy: Optional[str] = None


class GoalContributeRequest(BaseModel):
    amount: float = Field(..., gt=0)
    note: str = Field(default="", max_length=250)


class GoalWithdrawRequest(BaseModel):
    amount: Optional[float] = Field(default=None, gt=0)
    withdraw_all: bool = False
    reason: str = Field(default="", max_length=250)


class ChatAskRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    currency: str = Field(default="$")
    model: str = Field(default=DEFAULT_GEMINI_MODEL)
    api_key: Optional[str] = Field(default=None, max_length=256)


# -------------------- Helpers --------------------

def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "monthly_income_override": user.monthly_income_override,
        "existing_monthly_emi": user.existing_monthly_emi,
        "savings_upi_id": user.savings_upi_id or "",
        "savings_upi_name": user.savings_upi_name or "",
        "has_recovery_code": bool(getattr(user, "recovery_code_hash", "")),
        "two_factor_enabled": bool(getattr(user, "two_factor_enabled", False)),
        "token_version": int(getattr(user, "token_version", 1) or 1),
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


ADMIN_NOTIFICATION_KINDS = {"inquiry_new", "admin_audit", "admin_payment_review"}


def _notification_scope_filter(user: User):
    is_admin = is_admin_role(user.role)
    if is_admin:
        return or_(
            Notification.target_tab == "admin",
            Notification.kind.in_(ADMIN_NOTIFICATION_KINDS),
        )
    return and_(
        Notification.target_tab != "admin",
        ~Notification.kind.in_(ADMIN_NOTIFICATION_KINDS),
    )


def _create_notification(
    db: Session,
    user_id: int,
    kind: str,
    title: str,
    message: str,
    target_tab: str = "overview",
) -> None:
    db.add(
        Notification(
            user_id=user_id,
            kind=(kind or "info")[:40],
            title=str(title)[:160],
            message=str(message),
            target_tab=(target_tab or "overview")[:40],
            is_read=False,
        )
    )


def _notify_admins(
    db: Session,
    kind: str,
    title: str,
    message: str,
    target_tab: str = "admin",
    exclude_user_id: Optional[int] = None,
) -> None:
    admins = (
        db.query(User.id)
        .filter(User.role.in_(("admin", "super_admin")), User.is_active == True)  # noqa: E712
        .all()
    )
    for (admin_id,) in admins:
        if exclude_user_id is not None and admin_id == exclude_user_id:
            continue
        _create_notification(db, admin_id, kind, title, message, target_tab=target_tab)


def _emit_goal_payment_reminders(
    db: Session,
    user: User,
    goals: Optional[List[SavingsGoal]] = None,
) -> bool:
    """Create at most one daily reminder per active goal due soon (user role only)."""
    if is_admin_role(user.role):
        return False

    active_goals = [
        g
        for g in (
            goals
            if goals is not None
            else db.query(SavingsGoal)
            .filter(SavingsGoal.user_id == user.id, SavingsGoal.status == "active")
            .all()
        )
        if g.status == "active" and g.current_amount < g.target_amount
    ]
    if not active_goals:
        return False

    today = date.today()
    today_start = datetime.combine(today, datetime.min.time())
    existing_titles = {
        row[0]
        for row in db.query(Notification.title)
        .filter(
            Notification.user_id == user.id,
            Notification.kind == "goal_reminder",
            Notification.created_at >= today_start,
        )
        .all()
    }

    added = False
    for g in active_goals:
        remaining = round(max(0.0, g.target_amount - g.current_amount), 2)
        if remaining <= 0:
            continue

        reminder_msg = None
        if g.funding_mode == "auto_deduct" and g.auto_deduct_authorized and g.next_deduction_date:
            days_left = (g.next_deduction_date - today).days
            if 0 <= days_left <= 3:
                installment = (
                    float(g.auto_deduct_amount)
                    if g.auto_deduct_amount and g.auto_deduct_amount > 0
                    else round(g.target_amount / max(1, g.duration_months), 2)
                )
                due_amt = round(min(remaining, max(1.0, installment)), 2)
                when_txt = "today" if days_left == 0 else f"in {days_left} day(s)"
                reminder_msg = (
                    f"Scheduled goal payment of {due_amt:,.2f} for '{g.title}' is due {when_txt}."
                )
        elif g.target_date:
            days_left = (g.target_date - today).days
            if 0 <= days_left <= 7:
                when_txt = "today" if days_left == 0 else f"in {days_left} day(s)"
                reminder_msg = (
                    f"Target date for '{g.title}' is {when_txt} with {remaining:,.2f} remaining."
                )

        if not reminder_msg:
            continue
        title = f"Goal payment reminder: {g.title}"[:160]
        if title in existing_titles:
            continue
        _create_notification(
            db,
            user.id,
            "goal_reminder",
            title,
            reminder_msg,
            target_tab="goals",
        )
        existing_titles.add(title)
        added = True
    return added


def _serialize_notification(n: Notification) -> dict:
    return {
        "id": n.id,
        "kind": n.kind,
        "title": n.title,
        "message": n.message,
        "target_tab": n.target_tab,
        "is_read": bool(n.is_read),
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def _serialize_tx(tx: Transaction) -> dict:
    return {
        "id": tx.id,
        "user_id": tx.user_id,
        "batch_id": tx.batch_id,
        "tx_date": tx.tx_date.isoformat(),
        "tx_time": tx.tx_time or "",
        "description": tx.description,
        "merchant": tx.merchant,
        "amount": round(tx.amount, 2),
        "tx_type": tx.tx_type,
        "group_status": tx.group_status,
        "predicted_category": tx.predicted_category,
        "category": tx.category,
        "confidence": round(tx.confidence, 4),
        "classification_source": tx.classification_source,
        "user_notes": tx.user_notes or "",
    }


def _normalize_time_str(val: Optional[str]) -> str:
    if not val:
        return ""
    s = str(val).strip()
    if not s or s.lower() in ("nan", "nat", "none"):
        return ""
    parsed = pd.to_datetime(s, errors="coerce")
    if pd.isna(parsed):
        return ""
    return parsed.strftime("%H:%M:%S")


def _parse_date_value(val) -> date:
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, datetime):
        return val.date()
    parsed = pd.to_datetime(str(val), errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"Invalid date: {val}")
    return parsed.date()


def _norm_header(name: object) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", " ", str(name or "").lower()).strip()


def _detect_col(df_cols: List[object], candidates: List[str]) -> Optional[str]:
    import re

    norm_pairs = [(_norm_header(c), c) for c in df_cols]
    cand_norms = [_norm_header(cand) for cand in candidates]

    for cand in cand_norms:
        for c_norm, orig in norm_pairs:
            if c_norm == cand:
                return orig
    for cand in cand_norms:
        pat = re.compile(rf"\b{re.escape(cand)}\b")
        for c_norm, orig in norm_pairs:
            if pat.search(c_norm):
                return orig
    for cand in cand_norms:
        if len(cand) < 4:
            continue
        for c_norm, orig in norm_pairs:
            if cand in c_norm:
                return orig
    return None


def _clean_numeric_series(series: pd.Series) -> pd.Series:
    cleaned = (
        series.fillna("0")
        .astype(str)
        .str.replace(r"[\r\n]+", " ", regex=True)
        .str.replace(",", "", regex=False)
        .str.replace("$", "", regex=False)
        .str.replace("₹", "", regex=False)
        .str.replace("€", "", regex=False)
        .str.replace("£", "", regex=False)
        .str.replace(r"(?i)\b(?:rs\.?|inr|usd)\b", "", regex=True)
        .str.replace(r"(?i)\s*\(?(?:dr\.?|cr\.?|debit|credit)\)?\s*$", "", regex=True)
        .str.replace(r"^\((.+)\)$", r"-\1", regex=True)
        .str.replace("—", "0", regex=False)
        .str.replace("–", "0", regex=False)
        .str.strip()
    )
    cleaned = cleaned.replace({"": "0", "nan": "0", "NaN": "0", "None": "0", "-": "0", "--": "0", "nil": "0", "NIL": "0", "Nil": "0"})
    return pd.to_numeric(cleaned, errors="coerce")


def _infer_missing_columns(
    df: pd.DataFrame,
    date_col: Optional[str],
    desc_col: Optional[str],
    amount_col: Optional[str],
    debit_col: Optional[str],
    credit_col: Optional[str],
) -> tuple:
    """Data-driven fallback when a bank statement uses unfamiliar column header names."""
    sample = df.head(25)
    cols = [c for c in df.columns]

    if not date_col:
        for c in cols:
            s = sample[c].dropna().astype(str).str.strip()
            s = s[s != ""]
            if s.empty:
                continue
            # Ignore pure numbers (like Ref No / amounts) so they aren't misparsed as epoch dates
            if s.str.fullmatch(r"[\d,.\-]+").mean() >= 0.6:
                continue
            parsed = pd.to_datetime(s, errors="coerce", dayfirst=True)
            if parsed.notna().mean() >= 0.6:
                date_col = c
                break

    used = {c for c in (date_col, amount_col, debit_col, credit_col) if c is not None}

    if not amount_col and not debit_col and not credit_col:
        for c in cols:
            if c in used or "balance" in _norm_header(c):
                continue
            num = _clean_numeric_series(sample[c])
            raw_non_empty = sample[c].dropna().astype(str).str.strip()
            raw_non_empty = raw_non_empty[~raw_non_empty.isin(["", "-", "--", "nan"])]
            if not raw_non_empty.empty and num.notna().mean() >= 0.7:
                amount_col = c
                used.add(c)
                break

    if not desc_col:
        best_c = None
        best_len = 0.0
        for c in cols:
            if c in used:
                continue
            nh = _norm_header(c)
            if any(skip in nh for skip in ("balance", "ref", "cheque", "chq", "utr", "sno", "sr no")):
                continue
            s = sample[c].dropna().astype(str).str.strip()
            s = s[(s != "") & (s.str.lower() != "nan")]
            if s.empty:
                continue
            # Skip purely numeric columns
            if s.str.fullmatch(r"[\d,.\-\s]+").mean() >= 0.8:
                continue
            avg_len = float(s.str.len().mean())
            if avg_len > best_len:
                best_len = avg_len
                best_c = c
        desc_col = best_c

    return date_col, desc_col, amount_col


def _save_transaction_snapshot(
    user_id: int, db: Session, reason: str = "manual_reset"
) -> Optional[TransactionBackupSnapshot]:
    """Save a JSON snapshot of a user's transactions before reset/replace (max 3 retained)."""
    rows = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.tx_date.asc(), Transaction.id.asc())
        .all()
    )
    if not rows:
        return None
    snap = TransactionBackupSnapshot(
        user_id=user_id,
        reason=reason,
        row_count=len(rows),
        payload_json=json.dumps([_serialize_tx(tx) for tx in rows]),
    )
    db.add(snap)
    db.flush()

    stale = (
        db.query(TransactionBackupSnapshot)
        .filter(TransactionBackupSnapshot.user_id == user_id)
        .order_by(
            TransactionBackupSnapshot.created_at.desc(),
            TransactionBackupSnapshot.id.desc(),
        )
        .offset(3)
        .all()
    )
    for old_snap in stale:
        db.delete(old_snap)
    return snap


UPLOAD_GAP_CONFIRM_DAYS = 45


def _tx_dedup_key(
    tx_date_val: date,
    tx_time_val: str,
    amount_val: float,
    tx_type_val: str,
    desc_val: str,
) -> tuple:
    """Build a normalized signature for overlap deduplication across uploads."""
    norm_desc = " ".join((desc_val or "").strip().lower().split())
    norm_time = (tx_time_val or "").strip()
    return (
        tx_date_val.isoformat() if hasattr(tx_date_val, "isoformat") else str(tx_date_val),
        norm_time,
        round(abs(float(amount_val)), 2),
        (tx_type_val or "debit").strip().lower(),
        norm_desc,
    )


def _ingest_dataframe(
    df: pd.DataFrame, filename: str, user: User, db: Session, mode: str = "auto"
) -> dict:
    mode = (mode or "auto").strip().lower()
    if mode not in ("auto", "merge", "replace"):
        raise HTTPException(
            status_code=400,
            detail="Invalid upload mode. Expected auto, merge, or replace.",
        )
    if df.empty:
        raise HTTPException(status_code=400, detail="Uploaded file contains no rows.")

    cols = [str(c) for c in df.columns]
    df.columns = cols
    non_balance_cols = [
        c
        for c in cols
        if "balance" not in _norm_header(c) and not _norm_header(c).endswith(" bal")
    ]
    date_col = _detect_col(
        cols,
        [
            "date_time",
            "datetime",
            "timestamp",
            "transaction_date",
            "txn_date",
            "tran_date",
            "tx_date",
            "value_date",
            "posting_date",
            "posted_date",
            "entry_date",
            "date",
        ],
    )
    non_date_amt_cols = [
        c
        for c in non_balance_cols
        if c != date_col
        and not any(tok in _norm_header(c) for tok in ("date", "time", "ref", "cheque", "chq", "utr"))
        and "dt" not in _norm_header(c).split()
    ]
    time_col = _detect_col(
        [c for c in cols if c != date_col],
        ["tx_time", "transaction_time", "txn_time", "tran_time", "time"],
    )
    desc_col = _detect_col(
        cols,
        [
            "description",
            "transaction_remarks",
            "remarks",
            "remark",
            "narration",
            "particulars",
            "transaction_details",
            "details",
            "memo",
            "summary",
            "note",
            "notes",
            "title",
            "payee",
            "merchant",
            "beneficiary",
        ],
    )
    debit_col = _detect_col(
        [c for c in non_date_amt_cols if "type" not in _norm_header(c)],
        [
            "debit_inr",
            "debit_amount",
            "debit_amt",
            "withdrawal_amt",
            "withdrawal_amount",
            "withdrawal",
            "withdraw",
            "debit",
            "paid_out",
            "money_out",
            "outflow",
            "dr",
        ],
    )
    credit_col = _detect_col(
        [c for c in non_date_amt_cols if "type" not in _norm_header(c)],
        [
            "credit_inr",
            "credit_amount",
            "credit_amt",
            "deposit_amt",
            "deposit_amount",
            "deposit",
            "credit",
            "paid_in",
            "money_in",
            "inflow",
            "cr",
        ],
    )
    single_amt_cols = [
        c
        for c in non_date_amt_cols
        if c != debit_col
        and c != credit_col
        and not any(
            tok in _norm_header(c).split()
            for tok in ("debit", "credit", "withdrawal", "withdraw", "deposit", "outflow", "inflow", "dr", "cr")
        )
    ]
    amount_col = _detect_col(
        single_amt_cols,
        ["transaction_amount", "txn_amount", "tx_amount", "amount", "amt"]
        + ([] if (debit_col or credit_col) else ["value"]),
    )
    type_col = _detect_col(
        cols, ["transaction_type", "tx_type", "dr_cr", "credit_debit", "direction", "type"]
    )
    merchant_col = _detect_col(
        cols, ["merchant_or_payee", "merchant", "vendor", "payee", "counterparty"]
    )
    status_col = _detect_col(cols, ["status"])

    if not date_col or not desc_col or (not amount_col and not debit_col and not credit_col):
        date_col, desc_col, amount_col = _infer_missing_columns(
            df, date_col, desc_col, amount_col, debit_col, credit_col
        )

    has_split_amounts = bool(debit_col or credit_col)
    if not date_col or not desc_col or (not amount_col and not has_split_amounts):
        raise HTTPException(
            status_code=400,
            detail="Could not identify date, description/remarks, and amount (or Withdraw/Deposit / Debit/Credit) columns in this file.",
        )

    # Vectorized parsing for 50K+ row performance
    descs = df[desc_col].fillna("").astype(str).str.strip()
    valid_mask = (descs != "") & (descs.str.lower() != "nan")
    valid_mask = valid_mask & (
        ~descs.str.lower().str.contains(
            r"opening balance|closing balance|brought forward|carried forward|balance b/f|balance c/f|statement total",
            regex=True,
        )
    )

    # Skip failed/cancelled rows if Status column is present
    if status_col:
        statuses = df[status_col].fillna("").astype(str).str.strip().str.upper()
        valid_mask = valid_mask & (~statuses.isin(["FAILED", "CANCELLED", "CANCELED", "DECLINED", "REVERSED"]))

    raw_date_strs = df[date_col].fillna("").astype(str).str.replace(r"[\r\n]+", " ", regex=True).str.strip()
    sample_dates = raw_date_strs[valid_mask].head(50)
    use_dayfirst = bool(sample_dates.str.match(r"^\d{1,2}[-/]\d{1,2}[-/]\d{2,4}").any())
    # Handle numeric Excel serial dates (e.g., 45751) if present
    numeric_serials = pd.to_numeric(raw_date_strs, errors="coerce")
    serial_mask = numeric_serials.notna() & (numeric_serials >= 25000) & (numeric_serials <= 75000)
    try:
        parsed_dates = pd.to_datetime(raw_date_strs, format="mixed", errors="coerce", dayfirst=use_dayfirst)
    except (TypeError, ValueError):
        parsed_dates = pd.to_datetime(raw_date_strs, errors="coerce", dayfirst=use_dayfirst)
    if serial_mask.any():
        serial_dates = pd.to_datetime(numeric_serials[serial_mask], unit="D", origin="1899-12-30", errors="coerce")
        parsed_dates = parsed_dates.where(~serial_mask, serial_dates)

    split_types: Optional[List[str]] = None
    if has_split_amounts:
        debit_vals = _clean_numeric_series(df[debit_col]).fillna(0.0) if debit_col else pd.Series(0.0, index=df.index)
        credit_vals = _clean_numeric_series(df[credit_col]).fillna(0.0) if credit_col else pd.Series(0.0, index=df.index)
        split_amts = debit_vals.where(debit_vals > 0, credit_vals)
        split_types_series = pd.Series("debit", index=df.index).where(credit_vals <= 0, "credit")
    if amount_col and has_split_amounts:
        direct_amts = _clean_numeric_series(df[amount_col])
        use_direct = direct_amts.notna() & (direct_amts != 0)
        parsed_amts = direct_amts.where(use_direct, split_amts)
        # Preserve split credit/debit row types when falling back row-by-row
        row_split_flags = ~use_direct
    elif amount_col:
        parsed_amts = _clean_numeric_series(df[amount_col])
        row_split_flags = None
    else:
        parsed_amts = split_amts
        row_split_flags = None

    # Ignore trailing summary/footer rows that lack a valid date or numeric amount
    valid_mask = valid_mask & parsed_dates.notna() & parsed_amts.notna() & (parsed_amts != 0)
    if not valid_mask.any():
        raise HTTPException(
            status_code=400,
            detail="No valid non-zero transactions found. Check date, description, and amount/Debit/Credit columns.",
        )

    sub_descs = descs[valid_mask].tolist()
    sub_dates = parsed_dates[valid_mask].dt.date.tolist()
    sub_amts = parsed_amts[valid_mask].tolist()
    if not amount_col:
        split_types = split_types_series[valid_mask].tolist()
    elif row_split_flags is not None and row_split_flags[valid_mask].any():
        fallback_types = split_types_series[valid_mask].tolist()
        direct_types = (
            df.loc[valid_mask, type_col].fillna("").astype(str).str.strip().str.lower().tolist()
            if type_col
            else [""] * len(sub_amts)
        )
        split_types = [
            fallback_types[idx] if is_split else (direct_types[idx] or "debit")
            for idx, is_split in enumerate(row_split_flags[valid_mask].tolist())
        ]

    # Extract transaction time from dedicated time column or embedded timestamp in date column
    if time_col:
        raw_times = df.loc[valid_mask, time_col].fillna("").astype(str).str.strip()
        parsed_t = pd.to_datetime(raw_times, format="mixed", errors="coerce")
        sub_times = [
            t.strftime("%H:%M:%S") if pd.notna(t) else ""
            for t in parsed_t
        ]
    else:
        has_time_str = raw_date_strs[valid_mask].str.contains(r"\d{1,2}:\d{2}", regex=True)
        formatted_times = parsed_dates[valid_mask].dt.strftime("%H:%M:%S")
        sub_times = [
            formatted_times.iloc[idx] if has_time_str.iloc[idx] else ""
            for idx in range(len(sub_dates))
        ]

    if merchant_col:
        sub_merchants = df.loc[valid_mask, merchant_col].fillna("").astype(str).str.strip().tolist()
    else:
        sub_merchants = [""] * len(sub_descs)

    if type_col:
        raw_types = df.loc[valid_mask, type_col].fillna("").astype(str).str.strip().str.lower().tolist()
    else:
        raw_types = None

    credit_keywords = ("salary", "payroll", "payout", "dividend", "refund", "interest credited", "reimbursement")
    sub_types: List[str] = []
    for i, raw_amt in enumerate(sub_amts):
        if raw_types is not None and raw_types[i]:
            tval = raw_types[i]
            sub_types.append(
                "credit" if tval in ("credit", "cr", "income", "deposit", "inflow") else "debit"
            )
        elif split_types is not None:
            sub_types.append(split_types[i])
        elif raw_amt < 0:
            sub_types.append("debit")
        elif any(k in sub_descs[i].lower() for k in credit_keywords):
            sub_types.append("credit")
        else:
            sub_types.append("debit")

    new_min_date = min(sub_dates)
    new_max_date = max(sub_dates)

    existing_min, existing_max, existing_count = (
        db.query(
            func.min(Transaction.tx_date),
            func.max(Transaction.tx_date),
            func.count(Transaction.id),
        )
        .filter(Transaction.user_id == user.id)
        .first()
    )
    existing_count = int(existing_count or 0)

    gap_days = 0
    has_overlap = False
    if existing_count > 0 and existing_min and existing_max:
        if new_min_date > existing_max:
            gap_days = (new_min_date - existing_max).days
        elif existing_min > new_max_date:
            gap_days = (existing_min - new_max_date).days
        else:
            has_overlap = new_min_date <= existing_max and new_max_date >= existing_min

    if mode == "auto" and existing_count > 0 and gap_days >= UPLOAD_GAP_CONFIRM_DAYS:
        gap_months = round(gap_days / 30.4, 1)
        return {
            "status": "needs_confirmation",
            "reason": "large_gap",
            "gap_days": gap_days,
            "gap_months_approx": gap_months,
            "filename": filename,
            "existing_range": {
                "min_date": existing_min.isoformat(),
                "max_date": existing_max.isoformat(),
                "count": existing_count,
            },
            "new_range": {
                "min_date": new_min_date.isoformat(),
                "max_date": new_max_date.isoformat(),
                "count": len(sub_dates),
            },
            "message": (
                f"Detected a {gap_days}-day (~{gap_months} month) gap between your existing data "
                f"({existing_min.isoformat()} to {existing_max.isoformat()}) and this upload "
                f"({new_min_date.isoformat()} to {new_max_date.isoformat()}). "
                "Do you want to start fresh with the new data or merge both periods?"
            ),
        }

    replaced_count = 0
    if mode == "replace" and existing_count > 0:
        _save_transaction_snapshot(user.id, db, reason="upload_replace")
        replaced_count = (
            db.query(Transaction).filter(Transaction.user_id == user.id).delete()
        )
        db.query(UploadBatch).filter(UploadBatch.user_id == user.id).delete()
        has_overlap = False
        existing_counts: Counter = Counter()
    elif has_overlap:
        overlap_rows = (
            db.query(
                Transaction.tx_date,
                Transaction.tx_time,
                Transaction.amount,
                Transaction.tx_type,
                Transaction.description,
            )
            .filter(
                Transaction.user_id == user.id,
                Transaction.tx_date >= new_min_date,
                Transaction.tx_date <= new_max_date,
            )
            .all()
        )
        existing_counts = Counter(
            _tx_dedup_key(r.tx_date, r.tx_time, r.amount, r.tx_type, r.description)
            for r in overlap_rows
        )
    else:
        existing_counts = Counter()

    skipped_duplicates = 0
    if existing_counts:
        consumed_counts: Counter = Counter()
        keep_indices: List[int] = []
        for idx in range(len(sub_descs)):
            d_key = _tx_dedup_key(
                sub_dates[idx],
                sub_times[idx],
                sub_amts[idx],
                sub_types[idx],
                sub_descs[idx],
            )
            if consumed_counts[d_key] < existing_counts[d_key]:
                consumed_counts[d_key] += 1
                skipped_duplicates += 1
            else:
                keep_indices.append(idx)

        sub_descs = [sub_descs[idx] for idx in keep_indices]
        sub_dates = [sub_dates[idx] for idx in keep_indices]
        sub_times = [sub_times[idx] for idx in keep_indices]
        sub_merchants = [sub_merchants[idx] for idx in keep_indices]
        sub_amts = [sub_amts[idx] for idx in keep_indices]
        sub_types = [sub_types[idx] for idx in keep_indices]

    if not sub_descs:
        db.commit()
        return {
            "status": "completed",
            "mode_applied": mode,
            "batch_id": None,
            "filename": filename,
            "total_processed": 0,
            "categorised_count": 0,
            "uncategorised_count": 0,
            "skipped_duplicates": skipped_duplicates,
            "replaced_count": replaced_count,
            "overlap_detected": has_overlap,
            "new_range": {
                "min_date": new_min_date.isoformat(),
                "max_date": new_max_date.isoformat(),
            },
            "transactions": [],
        }

    # Single vectorized ML batch prediction across all rows
    ml_inputs = list(zip(sub_descs, sub_merchants, sub_types))
    preds = classifier.predict_batch(ml_inputs)

    # Apply user's learned VendorRules (deduplicated per unique description+merchant for 50K speed)
    user_rules = (
        db.query(VendorRule.vendor_signature, VendorRule.category)
        .filter(VendorRule.user_id == user.id)
        .all()
    )
    compiled_rules = compile_vendor_rules(user_rules)
    rule_cache: dict = {}

    batch = UploadBatch(user_id=user.id, filename=filename)
    db.add(batch)
    db.flush()

    now_ts = utcnow()
    rows_to_insert = []
    cat_count = 0
    uncat_count = 0

    for i in range(len(sub_descs)):
        pred = preds[i]
        cls_source = "ml_model"
        if compiled_rules:
            r_key = (sub_descs[i], sub_merchants[i])
            if r_key not in rule_cache:
                rule_cache[r_key] = match_vendor_rule(
                    sub_descs[i], sub_merchants[i], compiled_rules
                )
            matched_cat = rule_cache[r_key]
            if matched_cat:
                pred = {
                    "group_status": "categorised",
                    "predicted_category": matched_cat,
                    "category": matched_cat,
                    "confidence": 1.0,
                }
                cls_source = "user_rule"

        if pred["group_status"] == "categorised":
            cat_count += 1
        else:
            uncat_count += 1

        rows_to_insert.append(
            {
                "user_id": user.id,
                "batch_id": batch.id,
                "tx_date": sub_dates[i],
                "tx_time": (sub_times[i] or "")[:12],
                "description": (sub_descs[i] or "")[:500],
                "merchant": (sub_merchants[i] or "")[:200],
                "amount": abs(float(sub_amts[i])),
                "tx_type": sub_types[i],
                "group_status": pred["group_status"],
                "predicted_category": pred["predicted_category"],
                "category": pred["category"],
                "confidence": pred["confidence"],
                "classification_source": cls_source,
                "user_notes": "",
                "created_at": now_ts,
                "updated_at": now_ts,
            }
        )

    # Bulk insert in chunks for SQLite throughput
    chunk_size = 10000
    for start in range(0, len(rows_to_insert), chunk_size):
        db.bulk_insert_mappings(Transaction, rows_to_insert[start : start + chunk_size])

    batch.total_rows = len(rows_to_insert)
    batch.categorised_count = cat_count
    batch.uncategorised_count = uncat_count
    _create_notification(
        db,
        user.id,
        "statement_upload",
        f"Statement processed: {filename}",
        f"{len(rows_to_insert)} transaction(s) imported ({cat_count} categorised, {uncat_count} need review).",
        target_tab="transactions" if uncat_count > 0 else "dashboard",
    )
    db.commit()

    # Return sorted preview slice (all rows when <= 200, or first 200 rows when large)
    preview_sorted = sorted(rows_to_insert, key=lambda r: (r["tx_date"], r["tx_time"]))[:200]
    preview_serialized = [
        {
            "id": None,
            "user_id": r["user_id"],
            "batch_id": r["batch_id"],
            "tx_date": r["tx_date"].isoformat(),
            "tx_time": r["tx_time"],
            "description": r["description"],
            "merchant": r["merchant"],
            "amount": round(r["amount"], 2),
            "tx_type": r["tx_type"],
            "group_status": r["group_status"],
            "predicted_category": r["predicted_category"],
            "category": r["category"],
            "confidence": round(r["confidence"], 4),
            "classification_source": r["classification_source"],
            "user_notes": "",
        }
        for r in preview_sorted
    ]

    return {
        "status": "completed",
        "mode_applied": mode,
        "batch_id": batch.id,
        "filename": filename,
        "total_processed": len(rows_to_insert),
        "categorised_count": cat_count,
        "uncategorised_count": uncat_count,
        "skipped_duplicates": skipped_duplicates,
        "replaced_count": replaced_count,
        "overlap_detected": has_overlap,
        "new_range": {
            "min_date": new_min_date.isoformat(),
            "max_date": new_max_date.isoformat(),
        },
        "transactions": preview_serialized,
    }


def _ensure_category_exists(cat_name: str, db: Session) -> Category:
    clean = cat_name.strip()
    existing = db.query(Category).filter(Category.name.ilike(clean)).first()
    if existing:
        return existing
    new_cat = Category(
        name=clean,
        description=f"User-defined category: {clean}",
        keywords=clean.lower(),
        is_essential=False,
        color="#64748b",
    )
    db.add(new_cat)
    db.flush()
    return new_cat


def _save_rules_and_propagate(
    owner_user_id: int,
    classified_items: List[tuple],  # [(tx_id, description, merchant, category_name)]
    db: Session,
) -> tuple:
    """Persist vendor rules and auto-classify all matching transactions for the owner."""
    new_rules: List[tuple] = []
    excluded_ids = set()
    primary_sig = ""

    for tx_id, desc, merch, cat_name in classified_items:
        excluded_ids.add(tx_id)
        sigs = extract_vendor_signatures(desc, merch)
        if sigs and not primary_sig:
            primary_sig = sigs[0]
        for sig in sigs:
            existing_rule = (
                db.query(VendorRule)
                .filter(
                    VendorRule.user_id == owner_user_id,
                    VendorRule.vendor_signature == sig,
                )
                .first()
            )
            if existing_rule:
                existing_rule.category = cat_name
                existing_rule.sample_description = desc[:500]
            else:
                db.add(
                    VendorRule(
                        user_id=owner_user_id,
                        vendor_signature=sig,
                        sample_description=desc[:500],
                        category=cat_name,
                    )
                )
            new_rules.append((sig, cat_name))

    db.flush()
    propagated_count = 0
    if new_rules:
        compiled = compile_vendor_rules(new_rules)
        candidates = (
            db.query(
                Transaction.id,
                Transaction.description,
                Transaction.merchant,
                Transaction.category,
                Transaction.group_status,
            )
            .filter(
                Transaction.user_id == owner_user_id,
                Transaction.id.notin_(excluded_ids),
                Transaction.classification_source.in_(["ml_model", "user_rule"]),
            )
            .all()
        )
        updates = []
        now_ts = utcnow()
        for cid, cdesc, cmerch, ccat, cstatus in candidates:
            matched_cat = match_vendor_rule(cdesc, cmerch, compiled)
            if matched_cat and (cstatus != "categorised" or ccat != matched_cat):
                updates.append(
                    {
                        "id": cid,
                        "group_status": "categorised",
                        "predicted_category": matched_cat,
                        "category": matched_cat,
                        "confidence": 1.0,
                        "classification_source": "user_rule",
                        "updated_at": now_ts,
                    }
                )
        if updates:
            for start in range(0, len(updates), 10000):
                db.bulk_update_mappings(Transaction, updates[start : start + 10000])
            propagated_count = len(updates)

    return propagated_count, primary_sig


def _quick_refresh_ml_from_feedback(db: Session) -> None:
    """Fast (~25ms) incremental retrain so ML learns newly classified vendor patterns immediately."""
    categories = db.query(Category).all()
    feedback_txs = (
        db.query(Transaction)
        .filter(Transaction.classification_source.in_(["user_classified", "admin_rule"]))
        .order_by(Transaction.updated_at.desc())
        .limit(1000)
        .all()
    )
    classifier.train(categories, feedback_txs, compute_cv=False)


_ml_refresh_lock = threading.Lock()
_last_ml_refresh_ts = 0.0


def _quick_refresh_ml_background() -> None:
    """Run incremental ML refresh safely with lock + debounce to prevent CPU/RAM spikes."""
    global _last_ml_refresh_ts
    if not _ml_refresh_lock.acquire(blocking=False):
        return
    try:
        now = time.monotonic()
        if now - _last_ml_refresh_ts < 8.0:
            return
        bg_db = SessionLocal()
        try:
            _quick_refresh_ml_from_feedback(bg_db)
            _last_ml_refresh_ts = time.monotonic()
        finally:
            bg_db.close()
    except Exception:
        pass
    finally:
        _ml_refresh_lock.release()


# -------------------- Routes: Health & Auth --------------------

@app.api_route("/api/health", methods=["GET", "HEAD"])
async def health_check():
    return {"status": "ok", "model": classifier.get_info()}


@app.api_route("/api/ping", methods=["GET", "HEAD"])
async def ping_check():
    return Response(content="ok", media_type="text/plain")


def _finalize_verified_signup(db: Session, challenge_token: str, code: str) -> dict:
    challenge = decode_signup_challenge_token(challenge_token)
    clean_code = (code or "").strip()
    if not clean_code or not verify_password(clean_code, challenge["code_hash"]):
        raise HTTPException(
            status_code=400,
            detail="Invalid confirmation code. Please check your email and try again.",
        )

    email = challenge["email"]
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=email,
        full_name=challenge["full_name"],
        password_hash=challenge["password_hash"],
        recovery_code_hash="",
        role="user",
    )
    db.add(user)
    db.flush()
    _notify_admins(
        db,
        "admin_audit",
        f"New user registered: {user.full_name}",
        f"{user.email} verified their email and created an account.",
        target_tab="admin",
    )
    db.commit()
    db.refresh(user)
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user),
    }


@app.post("/api/auth/register/request-otp")
def request_register_otp(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    full_name = payload.full_name.strip()
    if len(full_name) < 2:
        raise HTTPException(status_code=400, detail="Please enter your full name.")

    code = generate_otp_code()
    delivery = send_email_otp(email, code, "confirming your new Finco account email")
    challenge_token = create_signup_challenge_token(
        email=email,
        full_name=full_name,
        password_hash=hash_password(payload.password),
        code_hash=hash_password(code),
    )
    return {
        "sent": True,
        "requires_email_verification": True,
        "challenge_token": challenge_token,
        "email": email,
        "expires_in_minutes": 10,
        **delivery,
    }


@app.post("/api/auth/register/verify-otp")
def verify_register_otp(payload: SignupOtpVerifyRequest, db: Session = Depends(get_db)):
    return _finalize_verified_signup(db, payload.challenge_token, payload.code)


@app.post("/api/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if not (payload.challenge_token or "").strip() or not (payload.code or "").strip():
        raise HTTPException(
            status_code=400,
            detail="Please confirm your email address with the 6-digit verification code first.",
        )
    return _finalize_verified_signup(db, payload.challenge_token, payload.code)


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _issue_user_otp(db: Session, user: User, purpose: str, purpose_label: str) -> dict:
    """Generate, dispatch via email, hash, and store a 6-digit OTP valid for 10 minutes."""
    code = generate_otp_code()
    delivery = send_email_otp(user.email, code, purpose_label)
    user.otp_code_hash = hash_password(code)
    user.otp_purpose = purpose
    user.otp_expires_at = _now_utc_naive() + timedelta(minutes=10)
    db.commit()
    return delivery


def _verify_user_otp(user: User, purpose: str, code: str) -> None:
    clean_code = (code or "").strip()
    if (
        not clean_code
        or getattr(user, "otp_purpose", "") != purpose
        or not getattr(user, "otp_code_hash", "")
        or not getattr(user, "otp_expires_at", None)
    ):
        raise HTTPException(
            status_code=400,
            detail="No active verification code found. Please request a new code.",
        )
    expires = user.otp_expires_at
    if expires.tzinfo is not None:
        expires = expires.astimezone(timezone.utc).replace(tzinfo=None)
    if _now_utc_naive() > expires:
        raise HTTPException(
            status_code=400,
            detail="Verification code has expired. Please request a new code.",
        )
    if not verify_password(clean_code, user.otp_code_hash):
        raise HTTPException(status_code=400, detail="Invalid verification code.")

    user.otp_code_hash = ""
    user.otp_purpose = ""
    user.otp_expires_at = None


@app.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    if getattr(user, "two_factor_enabled", False):
        challenge_token = create_2fa_challenge_token(user)
        delivery = _issue_user_otp(db, user, "login_2fa", "sign-in verification")
        return {
            "requires_2fa": True,
            "challenge_token": challenge_token,
            "email": user.email,
            "expires_in_minutes": 10,
            **delivery,
        }

    token = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user)}


@app.post("/api/auth/2fa/login-verify")
def verify_2fa_login(
    payload: TwoFactorLoginVerifyRequest,
    db: Session = Depends(get_db),
):
    claims = decode_2fa_challenge_token(payload.challenge_token)
    user = db.query(User).filter(User.id == claims["user_id"]).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    if int(getattr(user, "token_version", 1) or 1) != claims["tv"]:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    _verify_user_otp(user, "login_2fa", payload.code)
    db.commit()
    db.refresh(user)
    token = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user)}


@app.post("/api/auth/2fa/login-resend")
def resend_2fa_login_code(
    payload: TwoFactorChallengeTokenRequest,
    db: Session = Depends(get_db),
):
    claims = decode_2fa_challenge_token(payload.challenge_token)
    user = db.query(User).filter(User.id == claims["user_id"]).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    if not getattr(user, "two_factor_enabled", False):
        raise HTTPException(status_code=400, detail="Two-factor authentication is not enabled.")
    delivery = _issue_user_otp(db, user, "login_2fa", "sign-in verification")
    return {
        "sent": True,
        "email": user.email,
        "expires_in_minutes": 10,
        **delivery,
    }


@app.post("/api/auth/2fa/request-enable")
def request_enable_2fa(
    payload: TwoFactorEmailRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if getattr(current_user, "two_factor_enabled", False):
        raise HTTPException(status_code=400, detail="Two-factor authentication is already enabled.")
    if payload.email.strip().lower() != current_user.email.strip().lower():
        raise HTTPException(
            status_code=400,
            detail="Entered email does not match your account email address.",
        )
    delivery = _issue_user_otp(
        db, current_user, "enable_2fa", "activating two-factor authentication"
    )
    return {
        "sent": True,
        "email": current_user.email,
        "expires_in_minutes": 10,
        **delivery,
    }


@app.post("/api/auth/2fa/verify-enable")
def verify_enable_2fa(
    payload: TwoFactorCodeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _verify_user_otp(current_user, "enable_2fa", payload.code)
    current_user.two_factor_enabled = True
    if not is_admin_role(current_user.role):
        _create_notification(
            db,
            current_user.id,
            "profile_update",
            "Two-factor authentication enabled",
            f"Sign-in verification via one-time code sent to {current_user.email} is now active.",
            target_tab="overview",
        )
    db.commit()
    db.refresh(current_user)
    return {"two_factor_enabled": True, "user": _serialize_user(current_user)}


@app.post("/api/auth/2fa/request-disable")
def request_disable_2fa(
    payload: TwoFactorEmailRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not getattr(current_user, "two_factor_enabled", False):
        raise HTTPException(status_code=400, detail="Two-factor authentication is not enabled.")
    if payload.email.strip().lower() != current_user.email.strip().lower():
        raise HTTPException(
            status_code=400,
            detail="Entered email does not match your account email address.",
        )
    delivery = _issue_user_otp(
        db, current_user, "disable_2fa", "disabling two-factor authentication"
    )
    return {
        "sent": True,
        "email": current_user.email,
        "expires_in_minutes": 10,
        **delivery,
    }


@app.post("/api/auth/2fa/verify-disable")
def verify_disable_2fa(
    payload: TwoFactorCodeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _verify_user_otp(current_user, "disable_2fa", payload.code)
    current_user.two_factor_enabled = False
    if not is_admin_role(current_user.role):
        _create_notification(
            db,
            current_user.id,
            "profile_update",
            "Two-factor authentication disabled",
            "Email one-time code sign-in verification has been turned off.",
            target_tab="overview",
        )
    db.commit()
    db.refresh(current_user)
    return {"two_factor_enabled": False, "user": _serialize_user(current_user)}


@app.get("/api/auth/google/config")
def get_google_auth_config():
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    return {"enabled": bool(client_id), "client_id": client_id}


@app.post("/api/auth/google")
def google_auth_login(payload: GoogleAuthRequest, db: Session = Depends(get_db)):
    import secrets

    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(
            status_code=503,
            detail="Google Sign-In is not configured yet. Add GOOGLE_CLIENT_ID in backend/.env.",
        )

    google_info = verify_google_id_token(payload.credential.strip(), client_id)
    email = google_info["email"]
    user = db.query(User).filter(func.lower(User.email) == email).first()
    is_new_user = False

    if not user:
        is_new_user = True
        user = User(
            email=email,
            full_name=google_info["full_name"] or email.split("@")[0],
            password_hash=hash_password(secrets.token_urlsafe(32)),
            recovery_code_hash="",
            role="user",
            is_active=True,
        )
        db.add(user)
        db.flush()
        _notify_admins(
            db,
            "admin_audit",
            f"New Google sign-up: {user.full_name}",
            f"{user.email} registered using Google Sign-In.",
            target_tab="admin",
        )
        db.commit()
        db.refresh(user)
    else:
        if not user.is_active:
            raise HTTPException(status_code=403, detail="Account is disabled")

    if getattr(user, "two_factor_enabled", False):
        challenge_token = create_2fa_challenge_token(user)
        delivery = _issue_user_otp(db, user, "login_2fa", "sign-in verification")
        return {
            "requires_2fa": True,
            "challenge_token": challenge_token,
            "email": user.email,
            "expires_in_minutes": 10,
            **delivery,
        }

    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "is_new_user": is_new_user,
        "user": _serialize_user(user),
    }


class DeleteAccountRequest(BaseModel):
    confirmation_text: str = Field(..., min_length=1, max_length=32)


@app.get("/api/auth/me")
def get_me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)


def _delete_user_and_data(db: Session, target_user: User) -> None:
    """Remove all owned records and reviewer links before deleting a user account."""
    uid = target_user.id
    db.query(GoalPaymentRequest).filter(
        GoalPaymentRequest.reviewed_by == uid
    ).update({GoalPaymentRequest.reviewed_by: None}, synchronize_session=False)
    db.query(SupportInquiry).filter(
        SupportInquiry.reviewed_by == uid
    ).update({SupportInquiry.reviewed_by: None}, synchronize_session=False)

    db.query(SupportInquiry).filter(SupportInquiry.user_id == uid).delete(
        synchronize_session=False
    )
    db.query(TransactionBackupSnapshot).filter(
        TransactionBackupSnapshot.user_id == uid
    ).delete(synchronize_session=False)
    db.query(GoalPaymentRequest).filter(GoalPaymentRequest.user_id == uid).delete(
        synchronize_session=False
    )
    db.query(GoalLedgerEntry).filter(GoalLedgerEntry.user_id == uid).delete(
        synchronize_session=False
    )
    db.query(SavingsGoal).filter(SavingsGoal.user_id == uid).delete(
        synchronize_session=False
    )
    db.query(Transaction).filter(Transaction.user_id == uid).delete(
        synchronize_session=False
    )
    db.query(UploadBatch).filter(UploadBatch.user_id == uid).delete(
        synchronize_session=False
    )
    db.query(VendorRule).filter(VendorRule.user_id == uid).delete(
        synchronize_session=False
    )
    db.query(ChatMessage).filter(ChatMessage.user_id == uid).delete(
        synchronize_session=False
    )
    db.query(Notification).filter(Notification.user_id == uid).delete(
        synchronize_session=False
    )

    db.delete(target_user)


@app.delete("/api/auth/account")
def delete_my_account(
    payload: DeleteAccountRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.confirmation_text.strip().lower() != "delete":
        raise HTTPException(
            status_code=400,
            detail="Type 'delete' to confirm permanent account and data deletion.",
        )

    if is_super_admin_role(current_user.role):
        raise HTTPException(
            status_code=400,
            detail="Cannot delete the Super Admin account.",
        )

    if is_admin_role(current_user.role):
        other_admins = (
            db.query(User)
            .filter(
                User.role.in_(("admin", "super_admin")),
                User.is_active == True,  # noqa: E712
                User.id != current_user.id,
            )
            .count()
        )
        if other_admins == 0:
            raise HTTPException(
                status_code=400,
                detail="Cannot delete the only active admin account.",
            )

    _delete_user_and_data(db, current_user)
    db.commit()
    return {"deleted": True}


@app.patch("/api/auth/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    changed_fields = []
    if payload.full_name is not None and payload.full_name.strip():
        clean_name = payload.full_name.strip()
        if clean_name != current_user.full_name:
            current_user.full_name = clean_name
            changed_fields.append("display name")
    if payload.monthly_income_override is not None:
        next_income = (
            payload.monthly_income_override if payload.monthly_income_override > 0 else None
        )
        if next_income != current_user.monthly_income_override:
            current_user.monthly_income_override = next_income
            changed_fields.append("monthly income")
    if payload.existing_monthly_emi is not None:
        next_emi = max(0.0, payload.existing_monthly_emi)
        if next_emi != current_user.existing_monthly_emi:
            current_user.existing_monthly_emi = next_emi
            changed_fields.append("existing monthly EMI")
    if payload.savings_upi_id is not None:
        clean_upi = payload.savings_upi_id.strip()
        if clean_upi and not UPI_ID_RE.match(clean_upi):
            raise HTTPException(
                status_code=400,
                detail="Invalid UPI ID format (expected e.g. name@okicici or 98xxxx@ybl).",
            )
        if clean_upi != current_user.savings_upi_id:
            current_user.savings_upi_id = clean_upi
            changed_fields.append("savings UPI ID")
    if payload.savings_upi_name is not None:
        next_upi_name = payload.savings_upi_name.strip()[:120]
        if next_upi_name != current_user.savings_upi_name:
            current_user.savings_upi_name = next_upi_name
            changed_fields.append("savings UPI name")
    if changed_fields:
        _create_notification(
            db,
            current_user.id,
            "profile_update",
            "Profile settings updated",
            f"Updated {', '.join(changed_fields)} on your account.",
            target_tab="overview",
        )
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user)


@app.post("/api/auth/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    current_user.password_hash = hash_password(payload.new_password)
    if payload.logout_other_devices:
        current_user.token_version = int(getattr(current_user, "token_version", 1) or 1) + 1
    _create_notification(
        db,
        current_user.id,
        "profile_update",
        "Password changed",
        "Your account password was updated successfully.",
        target_tab="overview",
    )
    db.commit()
    db.refresh(current_user)
    new_token = create_access_token(current_user)
    return {
        "changed": True,
        "access_token": new_token,
        "token_type": "bearer",
        "user": _serialize_user(current_user),
    }


@app.post("/api/auth/recovery-code/regenerate")
def regenerate_recovery_code(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    code = generate_recovery_code()
    current_user.recovery_code_hash = hash_password(code)
    _create_notification(
        db,
        current_user.id,
        "profile_update",
        "Recovery key regenerated",
        "A new emergency recovery key was generated for your account.",
        target_tab="overview",
    )
    db.commit()
    db.refresh(current_user)
    return {
        "recovery_code": code,
        "user": _serialize_user(current_user),
    }


@app.post("/api/auth/reset-password")
def reset_password_with_recovery(
    payload: ResetPasswordRecoveryRequest,
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    stored_rec = getattr(user, "recovery_code_hash", "") if user else ""
    if (
        not user
        or not user.is_active
        or not stored_rec
        or not verify_password(payload.recovery_code.strip().upper(), stored_rec)
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid email or recovery key. Generate a recovery key inside Profile first if not configured.",
        )

    user.password_hash = hash_password(payload.new_password)
    user.token_version = int(getattr(user, "token_version", 1) or 1) + 1
    new_code = generate_recovery_code()
    user.recovery_code_hash = hash_password(new_code)
    db.commit()
    return {
        "reset": True,
        "method": "recovery_key",
        "new_recovery_code": new_code,
        "message": "Password reset successful and all previous sessions signed out.",
    }


@app.post("/api/auth/reset-password/request-otp")
def request_password_reset_otp(
    payload: ResetPasswordOtpRequest,
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    if (
        not os.environ.get("SMTP_HOST", "").strip()
        or not os.environ.get("SMTP_USER", "").strip()
        or not os.environ.get("SMTP_PASSWORD", "").strip()
    ):
        raise HTTPException(
            status_code=503,
            detail="Email delivery is not configured on the server yet. Use your Recovery Key or configure SMTP settings.",
        )

    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active:
        return {
            "sent": True,
            "email": email,
            "expires_in_minutes": 10,
            "delivery_mode": "email",
            "message": f"If an active account exists for {email}, a 6-digit password reset code has been sent.",
        }

    delivery = _issue_user_otp(db, user, "reset_password", "resetting your password")
    return {
        "sent": True,
        "email": user.email,
        "expires_in_minutes": 10,
        **delivery,
    }


@app.post("/api/auth/reset-password/verify-otp")
def reset_password_with_otp(
    payload: ResetPasswordOtpVerifyRequest,
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=400, detail="Invalid email or verification code.")

    _verify_user_otp(user, "reset_password", payload.code)
    user.password_hash = hash_password(payload.new_password)
    user.token_version = int(getattr(user, "token_version", 1) or 1) + 1
    if not is_admin_role(user.role):
        _create_notification(
            db,
            user.id,
            "profile_update",
            "Password reset completed",
            "Your account password was reset using an email one-time verification code.",
            target_tab="overview",
        )
    db.commit()
    return {
        "reset": True,
        "method": "email_otp",
        "message": "Password reset successful via Email OTP and all previous sessions signed out.",
    }


@app.post("/api/auth/logout-all")
def logout_all_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.token_version = int(getattr(current_user, "token_version", 1) or 1) + 1
    db.commit()
    return {
        "logged_out_all": True,
        "token_version": current_user.token_version,
    }


# -------------------- Routes: Categories --------------------

@app.get("/api/categories")
def list_categories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cats = db.query(Category).order_by(Category.name.asc()).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "description": c.description,
            "keywords": c.keywords,
            "is_essential": c.is_essential,
            "color": c.color,
        }
        for c in cats
    ]


@app.post("/api/categories")
def create_category(
    payload: CategoryCreateRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.query(Category).filter(Category.name.ilike(payload.name.strip())).first():
        raise HTTPException(status_code=400, detail="Category already exists")
    cat = Category(
        name=payload.name.strip(),
        description=payload.description.strip(),
        keywords=payload.keywords.strip(),
        is_essential=payload.is_essential,
        color=payload.color,
    )
    db.add(cat)
    db.flush()
    _notify_admins(
        db,
        "admin_audit",
        f"Category added: {cat.name}",
        f"{admin_user.full_name} created category '{cat.name}'.",
        target_tab="admin",
    )
    db.commit()
    db.refresh(cat)
    return {
        "id": cat.id,
        "name": cat.name,
        "description": cat.description,
        "keywords": cat.keywords,
        "is_essential": cat.is_essential,
        "color": cat.color,
    }


@app.put("/api/categories/{cat_id}")
def update_category(
    cat_id: int,
    payload: CategoryUpdateRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    if payload.description is not None:
        cat.description = payload.description
    if payload.keywords is not None:
        cat.keywords = payload.keywords
    if payload.is_essential is not None:
        cat.is_essential = payload.is_essential
    if payload.color is not None:
        cat.color = payload.color
    _notify_admins(
        db,
        "admin_audit",
        f"Category updated: {cat.name}",
        f"{admin_user.full_name} updated settings for '{cat.name}'.",
        target_tab="admin",
    )
    db.commit()
    db.refresh(cat)
    return {
        "id": cat.id,
        "name": cat.name,
        "description": cat.description,
        "keywords": cat.keywords,
        "is_essential": cat.is_essential,
        "color": cat.color,
    }


@app.delete("/api/categories/{cat_id}")
def delete_category(
    cat_id: int,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    cat_name = cat.name
    db.delete(cat)
    _notify_admins(
        db,
        "admin_audit",
        f"Category removed: {cat_name}",
        f"{admin_user.full_name} deleted category '{cat_name}'.",
        target_tab="admin",
    )
    db.commit()
    return {"deleted": True}


# -------------------- Routes: Transactions Upload & Classification --------------------

@app.post("/api/transactions/upload")
async def upload_transactions(
    file: UploadFile = File(...),
    mode: str = Query("auto"),
    password: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = file.filename or "transactions.csv"
    content = await file.read()
    try:
        df = parse_statement_file(filename, content, password=password)
    except FilePasswordRequiredError as exc:
        return {
            "status": "password_required",
            "reason": exc.reason,
            "filename": filename,
            "message": exc.message,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {exc}")

    return _ingest_dataframe(df, filename, current_user, db, mode=mode)


@app.post("/api/transactions/upload-sample")
def upload_sample_dataset(
    mode: str = Query("auto"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sample_path = BASE_DIR.parent / "sample_data" / "sample_transactions.csv"
    if not sample_path.exists():
        raise HTTPException(status_code=404, detail="Sample dataset not found")
    df = pd.read_csv(sample_path)
    return _ingest_dataframe(df, "sample_transactions.csv", current_user, db, mode=mode)


@app.get("/api/transactions/sample-csv")
def download_sample_csv():
    sample_path = BASE_DIR.parent / "sample_data" / "sample_transactions.csv"
    if not sample_path.exists():
        raise HTTPException(status_code=404, detail="Sample CSV not found")
    return FileResponse(
        path=str(sample_path),
        filename="sample_transactions.csv",
        media_type="text/csv",
    )


@app.post("/api/transactions/manual")
def add_manual_transaction(
    payload: ManualTransactionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user_rules = (
        db.query(VendorRule.vendor_signature, VendorRule.category)
        .filter(VendorRule.user_id == current_user.id)
        .all()
    )
    matched_cat = match_vendor_rule(
        payload.description, payload.merchant, compile_vendor_rules(user_rules)
    )
    if matched_cat:
        pred = {
            "group_status": "categorised",
            "predicted_category": matched_cat,
            "category": matched_cat,
            "confidence": 1.0,
        }
        cls_source = "user_rule"
    else:
        pred = classifier.predict(
            description=payload.description,
            merchant=payload.merchant,
            amount=payload.amount,
            tx_type=payload.tx_type,
        )
        cls_source = "ml_model"

    tx = Transaction(
        user_id=current_user.id,
        tx_date=payload.tx_date,
        tx_time=_normalize_time_str(payload.tx_time),
        description=payload.description.strip(),
        merchant=payload.merchant.strip(),
        amount=abs(payload.amount),
        tx_type=payload.tx_type.lower(),
        group_status=pred["group_status"],
        predicted_category=pred["predicted_category"],
        category=pred["category"],
        confidence=pred["confidence"],
        classification_source=cls_source,
    )
    db.add(tx)
    _create_notification(
        db,
        current_user.id,
        "statement_upload",
        "Data added",
        f"Added {tx.tx_type} entry '{tx.description}' ({tx.amount:,.2f}).",
        target_tab="transactions",
    )
    db.commit()
    db.refresh(tx)
    return _serialize_tx(tx)


@app.get("/api/transactions")
def list_transactions(
    group_status: str = Query("all", pattern="^(all|categorised|uncategorised)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    category: Optional[str] = None,
    search: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base_query = db.query(Transaction).filter(Transaction.user_id == current_user.id)
    if start_date:
        base_query = base_query.filter(Transaction.tx_date >= start_date)
    if end_date:
        base_query = base_query.filter(Transaction.tx_date <= end_date)
    if category and category != "all":
        base_query = base_query.filter(Transaction.category == category)
    if search:
        like = f"%{search.strip()}%"
        base_query = base_query.filter(
            (Transaction.description.ilike(like)) | (Transaction.merchant.ilike(like))
        )

    # Fast SQL aggregate counts for categorised vs uncategorised
    count_rows = (
        base_query.with_entities(Transaction.group_status, func.count(Transaction.id))
        .group_by(Transaction.group_status)
        .all()
    )
    counts_map = {status_val: int(cnt) for status_val, cnt in count_rows}
    cat_count = counts_map.get("categorised", 0)
    uncat_count = counts_map.get("uncategorised", 0)
    total_all = cat_count + uncat_count

    filtered_query = base_query
    if group_status != "all":
        filtered_query = filtered_query.filter(Transaction.group_status == group_status)

    if sort_order == "desc":
        filtered_query = filtered_query.order_by(
            Transaction.tx_date.desc(), Transaction.tx_time.desc(), Transaction.id.desc()
        )
    else:
        filtered_query = filtered_query.order_by(
            Transaction.tx_date.asc(), Transaction.tx_time.asc(), Transaction.id.asc()
        )

    total_matching = (
        cat_count
        if group_status == "categorised"
        else uncat_count
        if group_status == "uncategorised"
        else total_all
    )
    total_pages = max(1, math.ceil(total_matching / page_size))
    offset = (page - 1) * page_size
    page_rows = filtered_query.offset(offset).limit(page_size).all()

    serialized = [_serialize_tx(t) for t in page_rows]
    categorised = [t for t in serialized if t["group_status"] == "categorised"]
    uncategorised = [t for t in serialized if t["group_status"] == "uncategorised"]

    return {
        "items": serialized,
        "categorised": categorised,
        "uncategorised": uncategorised,
        "counts": {
            "total": total_all,
            "categorised": cat_count,
            "uncategorised": uncat_count,
        },
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_matching": total_matching,
            "total_pages": total_pages,
        },
    }


@app.get("/api/transactions/{tx_id}/matching-count")
def get_matching_transaction_count(
    tx_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.query(Transaction).filter(Transaction.id == tx_id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if tx.user_id != current_user.id and not is_admin_role(current_user.role):
        raise HTTPException(status_code=403, detail="Not authorized to view this transaction")

    sigs = extract_vendor_signatures(tx.description, tx.merchant)
    if not sigs:
        return {"matching_count": 0, "vendor_pattern": "", "has_existing_rule": False}

    primary_sig = sigs[0]
    has_rule = (
        db.query(VendorRule.id)
        .filter(
            VendorRule.user_id == tx.user_id,
            VendorRule.vendor_signature.in_(sigs),
        )
        .first()
        is not None
    )

    compiled = compile_vendor_rules([(sig, "match") for sig in sigs])
    candidates = (
        db.query(Transaction.id, Transaction.description, Transaction.merchant)
        .filter(
            Transaction.user_id == tx.user_id,
            Transaction.id != tx.id,
            Transaction.classification_source.in_(["ml_model", "user_rule"]),
        )
        .all()
    )
    matching_count = sum(
        1 for _, cdesc, cmerch in candidates if match_vendor_rule(cdesc, cmerch, compiled)
    )
    return {
        "matching_count": matching_count,
        "vendor_pattern": primary_sig,
        "has_existing_rule": has_rule,
    }


@app.patch("/api/transactions/{tx_id}/classify")
def classify_transaction(
    tx_id: int,
    payload: ClassifyTransactionRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.query(Transaction).filter(Transaction.id == tx_id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if tx.user_id != current_user.id and not is_admin_role(current_user.role):
        raise HTTPException(status_code=403, detail="Not authorized to modify this transaction")

    cat = _ensure_category_exists(payload.category, db)
    tx.category = cat.name
    tx.group_status = "categorised"
    tx.classification_source = "admin_rule" if is_admin_role(current_user.role) else "user_classified"
    tx.confidence = 1.0
    if payload.user_notes is not None:
        tx.user_notes = payload.user_notes.strip()

    if payload.apply_to_all:
        propagated_count, vendor_pattern = _save_rules_and_propagate(
            tx.user_id,
            [(tx.id, tx.description, tx.merchant, cat.name)],
            db,
        )
    else:
        propagated_count = 0
        sigs = extract_vendor_signatures(tx.description, tx.merchant)
        vendor_pattern = sigs[0] if sigs else ""

    db.commit()
    db.refresh(tx)
    if payload.apply_to_all:
        background_tasks.add_task(_quick_refresh_ml_background)

    return {
        **_serialize_tx(tx),
        "propagated_count": propagated_count,
        "vendor_pattern": vendor_pattern,
        "applied_to_all": payload.apply_to_all,
    }


@app.post("/api/transactions/bulk-classify")
def bulk_classify_transactions(
    payload: BulkClassifyRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updated = []
    items_by_user: dict = {}
    for item in payload.items:
        tx = db.query(Transaction).filter(Transaction.id == item.id).first()
        if not tx:
            continue
        if tx.user_id != current_user.id and not is_admin_role(current_user.role):
            continue
        cat = _ensure_category_exists(item.category, db)
        tx.category = cat.name
        tx.group_status = "categorised"
        tx.classification_source = "admin_rule" if is_admin_role(current_user.role) else "user_classified"
        tx.confidence = 1.0
        if item.user_notes is not None:
            tx.user_notes = item.user_notes.strip()
        updated.append(tx)
        items_by_user.setdefault(tx.user_id, []).append(
            (tx.id, tx.description, tx.merchant, cat.name)
        )

    total_propagated = 0
    for owner_id, grp in items_by_user.items():
        prop_cnt, _ = _save_rules_and_propagate(owner_id, grp, db)
        total_propagated += prop_cnt

    db.commit()
    for tx in updated:
        db.refresh(tx)
    if updated:
        background_tasks.add_task(_quick_refresh_ml_background)

    return {
        "updated_count": len(updated),
        "propagated_count": total_propagated,
        "items": [_serialize_tx(t) for t in updated],
    }


@app.get("/api/vendor-rules")
def list_vendor_rules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rules = (
        db.query(VendorRule)
        .filter(VendorRule.user_id == current_user.id)
        .order_by(VendorRule.updated_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "vendor_signature": r.vendor_signature,
            "sample_description": r.sample_description,
            "category": r.category,
        }
        for r in rules
    ]


@app.delete("/api/vendor-rules/{rule_id}")
def delete_vendor_rule(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(VendorRule).filter(VendorRule.id == rule_id).first()
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Rule not found")
    db.delete(rule)
    db.commit()
    return {"deleted": True}


@app.delete("/api/transactions/{tx_id}")
def delete_transaction(
    tx_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.query(Transaction).filter(Transaction.id == tx_id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if tx.user_id != current_user.id and not is_admin_role(current_user.role):
        raise HTTPException(status_code=403, detail="Not authorized")
    db.delete(tx)
    db.commit()
    return {"deleted": True}


@app.delete("/api/transactions/reset/all")
def reset_user_transactions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snap = _save_transaction_snapshot(current_user.id, db, reason="manual_reset")
    deleted_tx = db.query(Transaction).filter(Transaction.user_id == current_user.id).delete()
    db.query(UploadBatch).filter(UploadBatch.user_id == current_user.id).delete()
    db.commit()
    return {
        "deleted_transactions": deleted_tx,
        "snapshot_id": snap.id if snap else None,
    }


# -------------------- Routes: Analytics, AI Score & Loan Advisor --------------------

@app.get("/api/analytics/dashboard")
def get_analytics_dashboard(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(
        Transaction.tx_date,
        Transaction.amount,
        Transaction.tx_type,
        Transaction.group_status,
        Transaction.category,
        Transaction.classification_source,
    ).filter(Transaction.user_id == current_user.id)
    if start_date:
        query = query.filter(Transaction.tx_date >= start_date)
    if end_date:
        query = query.filter(Transaction.tx_date <= end_date)
    txs = query.all()
    categories = db.query(Category).all()
    return build_analytics_dashboard(txs, categories, current_user, currency=currency)


@app.post("/api/analytics/loan-simulate")
def simulate_loan(
    payload: LoanSimulateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    txs = (
        db.query(
            Transaction.tx_date,
            Transaction.amount,
            Transaction.tx_type,
            Transaction.group_status,
            Transaction.category,
            Transaction.classification_source,
        )
        .filter(Transaction.user_id == current_user.id)
        .all()
    )
    categories = db.query(Category).all()

    # Create transient user projection if user experiments with income/EMI inputs
    temp_user = User(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        password_hash="",
        role=current_user.role,
        monthly_income_override=(
            payload.monthly_income_override
            if payload.monthly_income_override is not None
            else current_user.monthly_income_override
        ),
        existing_monthly_emi=(
            payload.existing_monthly_emi
            if payload.existing_monthly_emi is not None
            else current_user.existing_monthly_emi
        ),
    )

    dash = build_analytics_dashboard(txs, categories, temp_user, currency=payload.currency)
    return compute_loan_recommendation(
        user=temp_user,
        savings_summary=dash["savings_summary"],
        ai_score=dash["ai_finance_score"]["score"],
        category_breakdown=dash["category_breakdown"],
        tenure_months=payload.tenure_months,
        annual_interest_rate=payload.annual_interest_rate,
        desired_loan_amount=payload.desired_loan_amount,
        desired_savings_while_loan=payload.desired_savings_while_loan,
        currency=payload.currency,
    )


# -------------------- Routes: Admin Console --------------------

@app.get("/api/admin/overview")
def admin_overview(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at.asc()).all()
    all_txs = db.query(
        Transaction.user_id,
        Transaction.tx_date,
        Transaction.amount,
        Transaction.tx_type,
        Transaction.group_status,
        Transaction.category,
    ).all()
    categories = db.query(Category).all()
    batches = db.query(UploadBatch).order_by(UploadBatch.created_at.desc()).limit(20).all()

    txs_by_user = {u.id: [] for u in users}
    total_cat = 0
    total_uncat = 0
    for uid, tx_date, amount, tx_type, group_status, category in all_txs:
        if group_status == "categorised":
            total_cat += 1
        else:
            total_uncat += 1
        if uid in txs_by_user:
            txs_by_user[uid].append((tx_date, amount, tx_type, group_status, category))

    user_summaries = []
    scores = []
    for u in users:
        u_txs = txs_by_user.get(u.id, [])
        u_cat = sum(1 for t in u_txs if t[3] == "categorised")
        u_uncat = len(u_txs) - u_cat
        sav = _compute_monthly_averages(u_txs, u)
        score_obj = compute_ai_finance_score(u_txs, categories, u, sav)
        if u_txs:
            scores.append(score_obj["score"])
        user_summaries.append(
            {
                **_serialize_user(u),
                "total_transactions": len(u_txs),
                "categorised_count": u_cat,
                "uncategorised_count": u_uncat,
                "monthly_savings": sav["monthly_savings"],
                "ai_score": score_obj["score"],
                "ai_grade": score_obj["grade"],
            }
        )

    return {
        "stats": {
            "total_users": len(users),
            "total_transactions": len(all_txs),
            "total_categorised": total_cat,
            "total_uncategorised": total_uncat,
            "average_ai_score": round(sum(scores) / len(scores), 1) if scores else 0,
            "total_categories": len(categories),
        },
        "users": user_summaries,
        "recent_batches": [
            {
                "id": b.id,
                "user_id": b.user_id,
                "filename": b.filename,
                "total_rows": b.total_rows,
                "categorised_count": b.categorised_count,
                "uncategorised_count": b.uncategorised_count,
                "created_at": b.created_at.isoformat() if b.created_at else None,
            }
            for b in batches
        ],
    }


@app.get("/api/admin/transactions")
def admin_list_transactions(
    user_id: Optional[int] = None,
    group_status: str = Query("all", pattern="^(all|categorised|uncategorised)$"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(Transaction)
    if user_id:
        query = query.filter(Transaction.user_id == user_id)
    if group_status != "all":
        query = query.filter(Transaction.group_status == group_status)
    if sort_order == "desc":
        query = query.order_by(
            Transaction.tx_date.desc(), Transaction.tx_time.desc(), Transaction.id.desc()
        )
    else:
        query = query.order_by(
            Transaction.tx_date.asc(), Transaction.tx_time.asc(), Transaction.id.asc()
        )

    txs = query.limit(500).all()
    users_by_id = {u.id: u.email for u in db.query(User).all()}
    return {
        "items": [
            {**_serialize_tx(t), "user_email": users_by_id.get(t.user_id, "")}
            for t in txs
        ]
    }


@app.post("/api/admin/users", status_code=201)
def super_admin_create_user(
    payload: SuperAdminCreateUserRequest,
    super_admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    existing = db.query(User).filter(func.lower(User.email) == email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    recovery_code = generate_recovery_code()
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        recovery_code_hash=hash_password(recovery_code),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    _notify_admins(
        db,
        "admin_audit",
        f"New {user.role} created: {user.full_name}",
        f"{super_admin.full_name} created {user.role} account {user.email}.",
        target_tab="admin",
    )
    db.commit()
    db.refresh(user)
    return {
        "user": _serialize_user(user),
        "recovery_code": recovery_code,
    }


@app.patch("/api/admin/users/{user_id}/role")
def admin_update_user(
    user_id: int,
    payload: UserRoleUpdateRequest,
    super_admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if is_super_admin_role(target.role) or target.id == super_admin.id:
        raise HTTPException(
            status_code=400,
            detail="Cannot modify or revoke the Super Admin account.",
        )
    if payload.role is not None and payload.role not in ("admin", "user"):
        raise HTTPException(
            status_code=400,
            detail="Role must be 'admin' or 'user'.",
        )
    prev_role = target.role
    prev_active = target.is_active
    changes = []
    if payload.role in ("admin", "user") and payload.role != prev_role:
        target.role = payload.role
        changes.append(f"role changed to {payload.role.upper()}")
        target.token_version = int(getattr(target, "token_version", 1) or 1) + 1
    if payload.is_active is not None and payload.is_active != prev_active:
        target.is_active = payload.is_active
        changes.append("account enabled" if payload.is_active else "account disabled")
        if not payload.is_active:
            target.token_version = int(getattr(target, "token_version", 1) or 1) + 1
    if changes:
        summary = ", ".join(changes)
        _notify_admins(
            db,
            "admin_audit",
            f"Account updated: {target.full_name}",
            f"{super_admin.full_name} updated {target.email} ({summary}).",
            target_tab="admin",
        )
        if target.role != prev_role and not is_admin_role(target.role) and target.id != super_admin.id:
            _create_notification(
                db,
                target.id,
                "profile_update",
                f"Account role updated to {target.role.upper()}",
                f"Super Admin updated your role from {prev_role} to {target.role}.",
                target_tab="overview",
            )
    db.commit()
    db.refresh(target)
    return _serialize_user(target)


@app.delete("/api/admin/users/{user_id}")
def super_admin_delete_user(
    user_id: int,
    super_admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if is_super_admin_role(target.role) or target.id == super_admin.id:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete the Super Admin account.",
        )

    target_name = target.full_name
    target_email = target.email
    target_role = target.role
    _delete_user_and_data(db, target)
    _notify_admins(
        db,
        "admin_audit",
        f"Account deleted: {target_name}",
        f"{super_admin.full_name} deleted {target_role} account {target_email}.",
        target_tab="admin",
    )
    db.commit()
    return {
        "deleted": True,
        "user_id": user_id,
        "email": target_email,
        "role": target_role,
    }


@app.get("/api/admin/ml/status")
def admin_ml_status(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    history = (
        db.query(MLModelMetadata)
        .order_by(MLModelMetadata.trained_at.desc(), MLModelMetadata.id.desc())
        .limit(10)
        .all()
    )
    feedback_count = (
        db.query(Transaction)
        .filter(Transaction.classification_source.in_(["user_classified", "admin_rule"]))
        .count()
    )
    return {
        "current_model": classifier.get_info(),
        "pending_feedback_count": feedback_count,
        "history": [
            {
                "id": h.id,
                "version": h.version,
                "accuracy": h.accuracy,
                "training_samples": h.training_samples,
                "user_feedback_samples": h.user_feedback_samples,
                "confidence_threshold": h.confidence_threshold,
                "categories": json.loads(h.categories_json or "[]"),
                "trained_at": h.trained_at.isoformat() if h.trained_at else None,
            }
            for h in history
        ],
    }


@app.post("/api/admin/ml/retrain")
def admin_retrain_model(
    payload: RetrainRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if payload.confidence_threshold is not None:
        classifier.confidence_threshold = payload.confidence_threshold

    categories = db.query(Category).all()
    feedback_txs = (
        db.query(Transaction)
        .filter(Transaction.classification_source.in_(["user_classified", "admin_rule"]))
        .all()
    )
    prev_count = db.query(MLModelMetadata).count()
    new_version = f"v1.{prev_count + 1}.0"
    info = classifier.train(categories, feedback_txs, version=new_version)
    sync_model_metadata(db, info)

    reclassified = 0
    if payload.reclassify_existing:
        ml_rows = (
            db.query(
                Transaction.id,
                Transaction.description,
                Transaction.merchant,
                Transaction.tx_type,
            )
            .filter(Transaction.classification_source == "ml_model")
            .all()
        )
        if ml_rows:
            preds = classifier.predict_batch([(r[1], r[2], r[3]) for r in ml_rows])
            updates = [
                {
                    "id": ml_rows[i][0],
                    "group_status": preds[i]["group_status"],
                    "predicted_category": preds[i]["predicted_category"],
                    "category": preds[i]["category"],
                    "confidence": preds[i]["confidence"],
                }
                for i in range(len(ml_rows))
            ]
            for start in range(0, len(updates), 10000):
                db.bulk_update_mappings(Transaction, updates[start : start + 10000])
            reclassified = len(updates)
            db.commit()

    _notify_admins(
        db,
        "admin_audit",
        f"Classifier updated ({new_version})",
        f"{admin_user.full_name} retrained classifier ({(info.get('accuracy', 0) * 100):.1f}% accuracy, {reclassified} row(s) reclassified).",
        target_tab="admin",
    )
    db.commit()

    return {
        "model": info,
        "reclassified_transactions": reclassified,
    }


# -------------------- Routes: Savings Goals & Vault --------------------

def _compute_next_deduction_date(
    deduction_day: int, after_date: date, include_today: bool = False
) -> date:
    day = max(1, min(28, int(deduction_day)))
    year, month = after_date.year, after_date.month
    candidate = date(year, month, day)
    if candidate > after_date or (include_today and candidate == after_date):
        return candidate
    if month == 12:
        return date(year + 1, 1, day)
    return date(year, month + 1, day)


def _execute_goal_auto_deduct(goal: SavingsGoal, db: Session, today: date) -> Optional[float]:
    remaining = round(max(0.0, goal.target_amount - goal.current_amount), 2)
    if remaining <= 0:
        if goal.status == "active":
            goal.status = "completed"
        return None
    installment = (
        float(goal.auto_deduct_amount)
        if goal.auto_deduct_amount and goal.auto_deduct_amount > 0
        else round(goal.target_amount / max(1, goal.duration_months), 2)
    )
    deduct_amt = round(min(remaining, max(1.0, installment)), 2)
    goal.current_amount = round(goal.current_amount + deduct_amt, 2)
    goal.last_deducted_month = today.strftime("%Y-%m")
    goal.next_deduction_date = _compute_next_deduction_date(
        goal.deduction_day or 1, today, include_today=False
    )
    if goal.current_amount >= goal.target_amount:
        was_completed = goal.status == "completed"
        goal.status = "completed"
        if not was_completed:
            _create_notification(
                db,
                goal.user_id,
                "goal_completed",
                f"Goal completed: {goal.title}",
                f"Auto-deduction completed your target of {goal.target_amount:,.2f} for '{goal.title}'!",
                target_tab="goals",
            )
    _create_notification(
        db,
        goal.user_id,
        "goal_payment",
        f"Goal payment successful: {goal.title}",
        f"Scheduled auto-deduction of {deduct_amt:,.2f} was credited to '{goal.title}'.",
        target_tab="goals",
    )
    db.add(
        GoalLedgerEntry(
            goal_id=goal.id,
            user_id=goal.user_id,
            entry_type="auto_deduct",
            amount=deduct_amt,
            note=f"Scheduled monthly auto-deduction (day {goal.deduction_day or 1})",
        )
    )
    return deduct_amt


def _get_user_agg(db: Session, user: User) -> dict:
    txs = (
        db.query(
            Transaction.tx_date,
            Transaction.amount,
            Transaction.tx_type,
            Transaction.group_status,
            Transaction.category,
            Transaction.classification_source,
        )
        .filter(Transaction.user_id == user.id)
        .all()
    )
    categories = db.query(Category).all()
    return _single_pass_aggregate(txs, categories, user)


def _goal_monthly_share(goal: SavingsGoal) -> float:
    if goal.status != "active" or goal.current_amount >= goal.target_amount:
        return 0.0
    remaining = max(0.0, goal.target_amount - goal.current_amount)
    if goal.funding_mode == "auto_deduct" and goal.auto_deduct_amount and goal.auto_deduct_amount > 0:
        return round(min(remaining, goal.auto_deduct_amount), 2)
    return round(remaining / max(1, goal.duration_months), 2)


def _serialize_goal(
    goal: SavingsGoal,
    user: User,
    agg: dict,
    other_goals_commitment: float,
    currency: str = "$",
) -> dict:
    breakdown = compute_goal_breakdown(
        user=user,
        savings_summary=agg["savings_summary"],
        category_breakdown=agg["category_breakdown"],
        target_amount=goal.target_amount,
        current_amount=goal.current_amount,
        period_type=goal.period_type,
        duration_months=goal.duration_months,
        target_date=goal.target_date,
        funding_mode=goal.funding_mode,
        deduction_day=goal.deduction_day,
        auto_deduct_amount=goal.auto_deduct_amount,
        lock_policy=goal.lock_policy,
        other_goals_monthly_commitment=other_goals_commitment,
        currency=currency,
    )
    is_unlocked = (
        goal.lock_policy != "locked" or goal.current_amount >= goal.target_amount
    )
    return {
        "id": goal.id,
        "title": goal.title,
        "target_amount": round(goal.target_amount, 2),
        "current_amount": round(goal.current_amount, 2),
        "period_type": goal.period_type,
        "duration_months": goal.duration_months,
        "target_date": goal.target_date.isoformat() if goal.target_date else None,
        "funding_mode": goal.funding_mode,
        "deduction_day": goal.deduction_day,
        "auto_deduct_authorized": goal.auto_deduct_authorized,
        "auto_deduct_amount": goal.auto_deduct_amount,
        "next_deduction_date": (
            goal.next_deduction_date.isoformat() if goal.next_deduction_date else None
        ),
        "last_deducted_month": goal.last_deducted_month,
        "lock_policy": goal.lock_policy,
        "payment_provider": goal.payment_provider or "local",
        "gateway_plan_id": goal.gateway_plan_id,
        "gateway_subscription_id": goal.gateway_subscription_id,
        "gateway_mandate_status": goal.gateway_mandate_status or "none",
        "is_unlocked": is_unlocked,
        "status": goal.status,
        "created_at": goal.created_at.isoformat() if goal.created_at else None,
        "breakdown": breakdown,
        "ledger": [
            {
                "id": entry.id,
                "entry_type": entry.entry_type,
                "amount": round(entry.amount, 2),
                "payment_method": getattr(entry, "payment_method", "manual") or "manual",
                "payment_ref": getattr(entry, "payment_ref", "") or "",
                "note": entry.note,
                "created_at": entry.created_at.isoformat() if entry.created_at else None,
            }
            for entry in (goal.ledger_entries or [])[:15]
        ],
        "payment_requests": [
            {
                "id": req.id,
                "amount": round(req.amount, 2),
                "utr": req.utr,
                "status": req.status,
                "note": req.note,
                "admin_note": req.admin_note,
                "created_at": req.created_at.isoformat() if req.created_at else None,
                "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
            }
            for req in (goal.payment_requests or [])[:15]
        ],
    }


def _build_serialized_goal_response(
    goal: SavingsGoal, user: User, db: Session, currency: str = "$"
) -> dict:
    db.refresh(goal)
    agg = _get_user_agg(db, user)
    other_goals = (
        db.query(SavingsGoal)
        .filter(
            SavingsGoal.user_id == user.id,
            SavingsGoal.status == "active",
            SavingsGoal.id != goal.id,
        )
        .all()
    )
    other_commitment = round(sum(_goal_monthly_share(g) for g in other_goals), 2)
    return _serialize_goal(goal, user, agg, other_commitment, currency=currency)


@app.post("/api/goals/preview")
def preview_goal_breakdown(
    payload: GoalPreviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agg = _get_user_agg(db, current_user)
    active_goals = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id, SavingsGoal.status == "active")
        .all()
    )
    other_commitment = round(sum(_goal_monthly_share(g) for g in active_goals), 2)
    return compute_goal_breakdown(
        user=current_user,
        savings_summary=agg["savings_summary"],
        category_breakdown=agg["category_breakdown"],
        target_amount=payload.target_amount,
        current_amount=payload.current_amount,
        period_type=payload.period_type,
        duration_months=payload.duration_months,
        target_date=payload.target_date,
        funding_mode=payload.funding_mode,
        deduction_day=payload.deduction_day,
        auto_deduct_amount=payload.auto_deduct_amount,
        lock_policy=payload.lock_policy,
        other_goals_monthly_commitment=other_commitment,
        currency=payload.currency,
    )


@app.get("/api/goals")
def list_goals(
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goals = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id)
        .order_by(SavingsGoal.created_at.desc(), SavingsGoal.id.desc())
        .all()
    )

    today = date.today()
    current_ym = today.strftime("%Y-%m")
    auto_deducted_events = []
    for g in goals:
        if (
            g.status == "active"
            and g.funding_mode == "auto_deduct"
            and g.auto_deduct_authorized
            and g.next_deduction_date is not None
            and g.next_deduction_date <= today
            and g.last_deducted_month != current_ym
            and g.current_amount < g.target_amount
        ):
            amt = _execute_goal_auto_deduct(g, db, today)
            if amt:
                auto_deducted_events.append({"goal_id": g.id, "title": g.title, "amount": amt})

    reminders_added = _emit_goal_payment_reminders(db, current_user, goals=goals)
    if auto_deducted_events or reminders_added:
        db.commit()
        if auto_deducted_events:
            for g in goals:
                db.refresh(g)

    agg = _get_user_agg(db, current_user)
    shares = {g.id: _goal_monthly_share(g) for g in goals}
    total_commitment = round(sum(shares.values()), 2)

    existing_emi = float(current_user.existing_monthly_emi or 0.0)
    net_free_savings = round(
        float(agg["savings_summary"].get("monthly_savings", 0.0) or 0.0) - existing_emi, 2
    )

    serialized = [
        _serialize_goal(
            g,
            current_user,
            agg,
            other_goals_commitment=round(max(0.0, total_commitment - shares.get(g.id, 0.0)), 2),
            currency=currency,
        )
        for g in goals
    ]

    return {
        "goals": serialized,
        "auto_deducted_events": auto_deducted_events,
        "summary": {
            "total_goals": len(goals),
            "active_goals": sum(1 for g in goals if g.status == "active"),
            "completed_goals": sum(
                1 for g in goals if g.status in ("completed", "collected")
            ),
            "total_saved_in_goals": round(sum(g.current_amount for g in goals), 2),
            "total_target_amount": round(
                sum(g.target_amount for g in goals if g.status != "collected"), 2
            ),
            "monthly_goal_commitment": total_commitment,
            "net_free_savings": net_free_savings,
            "remaining_free_savings": round(net_free_savings - total_commitment, 2),
        },
    }


@app.post("/api/goals", status_code=201)
def create_goal(
    payload: GoalCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    period = (payload.period_type or "yearly").lower()
    if period not in ("monthly", "quarterly", "yearly", "custom"):
        raise HTTPException(
            status_code=400,
            detail="period_type must be monthly, quarterly, yearly, or custom",
        )
    funding_mode = (payload.funding_mode or "piggybank").lower()
    if funding_mode not in ("auto_deduct", "piggybank"):
        raise HTTPException(
            status_code=400,
            detail="funding_mode must be auto_deduct or piggybank",
        )
    lock_policy = (payload.lock_policy or "emergency_flexible").lower()
    if lock_policy not in ("emergency_flexible", "locked"):
        raise HTTPException(
            status_code=400,
            detail="lock_policy must be emergency_flexible or locked",
        )
    if funding_mode == "auto_deduct":
        if not payload.auto_deduct_authorized:
            raise HTTPException(
                status_code=400,
                detail="Please grant account auto-deduction consent or choose Piggybank mode.",
            )
        if not payload.deduction_day:
            raise HTTPException(
                status_code=400,
                detail="Please choose which day of the month (1-28) to auto-deduct.",
            )

    effective_months = resolve_goal_duration_months(
        period_type=period,
        duration_months=payload.duration_months,
        target_date=payload.target_date,
    )
    remaining_init = max(0.0, payload.target_amount - payload.current_amount)
    auto_amt = payload.auto_deduct_amount
    if funding_mode == "auto_deduct" and (auto_amt is None or auto_amt <= 0):
        auto_amt = round(remaining_init / effective_months, 2) if remaining_init > 0 else 0.0

    today = date.today()
    next_deduct_dt = (
        _compute_next_deduction_date(
            payload.deduction_day,
            today,
            include_today=bool(payload.deduct_first_installment_now),
        )
        if funding_mode == "auto_deduct"
        else None
    )

    initial_status = (
        "completed" if payload.current_amount >= payload.target_amount else "active"
    )
    goal = SavingsGoal(
        user_id=current_user.id,
        title=payload.title.strip(),
        target_amount=round(payload.target_amount, 2),
        current_amount=round(payload.current_amount, 2),
        period_type=period,
        duration_months=effective_months,
        target_date=payload.target_date,
        funding_mode=funding_mode,
        deduction_day=payload.deduction_day if funding_mode == "auto_deduct" else None,
        auto_deduct_authorized=(
            bool(payload.auto_deduct_authorized) if funding_mode == "auto_deduct" else False
        ),
        auto_deduct_amount=round(auto_amt, 2) if auto_amt else None,
        next_deduction_date=next_deduct_dt,
        lock_policy=lock_policy,
        status=initial_status,
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)

    if payload.current_amount > 0:
        db.add(
            GoalLedgerEntry(
                goal_id=goal.id,
                user_id=current_user.id,
                entry_type="deposit",
                amount=round(payload.current_amount, 2),
                note="Initial deposit into goal",
            )
        )
        db.commit()

    if (
        funding_mode == "auto_deduct"
        and payload.auto_deduct_authorized
        and payload.deduct_first_installment_now
        and goal.current_amount < goal.target_amount
    ):
        _execute_goal_auto_deduct(goal, db, today)
        db.commit()

    return _build_serialized_goal_response(goal, current_user, db, currency=payload.currency)


@app.patch("/api/goals/{goal_id}")
def update_goal(
    goal_id: int,
    payload: GoalUpdateRequest,
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    if payload.title is not None:
        goal.title = payload.title.strip()

    if payload.lock_policy is not None:
        lp = payload.lock_policy.lower()
        if lp not in ("emergency_flexible", "locked"):
            raise HTTPException(status_code=400, detail="Invalid lock_policy")
        if (
            goal.lock_policy == "locked"
            and lp == "emergency_flexible"
            and 0 < goal.current_amount < goal.target_amount
        ):
            raise HTTPException(
                status_code=403,
                detail="Cannot unlock a Locked goal until 100% of the target amount is collected.",
            )
        goal.lock_policy = lp

    if payload.funding_mode is not None:
        fm = payload.funding_mode.lower()
        if fm not in ("auto_deduct", "piggybank"):
            raise HTTPException(status_code=400, detail="Invalid funding_mode")
        goal.funding_mode = fm

    if payload.deduction_day is not None:
        goal.deduction_day = payload.deduction_day

    if payload.auto_deduct_authorized is not None:
        goal.auto_deduct_authorized = payload.auto_deduct_authorized

    if payload.auto_deduct_amount is not None:
        goal.auto_deduct_amount = round(payload.auto_deduct_amount, 2)

    if goal.funding_mode == "auto_deduct":
        if not goal.auto_deduct_authorized:
            raise HTTPException(
                status_code=400,
                detail="Please grant auto-deduction consent or switch to Piggybank mode.",
            )
        if not goal.deduction_day:
            goal.deduction_day = 1
        if not goal.auto_deduct_amount or goal.auto_deduct_amount <= 0:
            rem = max(0.0, goal.target_amount - goal.current_amount)
            goal.auto_deduct_amount = round(rem / max(1, goal.duration_months), 2)
        if not goal.next_deduction_date:
            goal.next_deduction_date = _compute_next_deduction_date(
                goal.deduction_day, date.today(), include_today=False
            )
    else:
        goal.auto_deduct_authorized = False
        goal.next_deduction_date = None

    db.commit()
    return _build_serialized_goal_response(goal, current_user, db, currency=currency)


@app.post("/api/goals/{goal_id}/contribute")
def contribute_to_goal(
    goal_id: int,
    payload: GoalContributeRequest,
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    if goal.status == "collected":
        raise HTTPException(status_code=400, detail="This goal has already been collected.")

    added = round(payload.amount, 2)
    was_completed = goal.status == "completed"
    goal.current_amount = round(goal.current_amount + added, 2)
    if goal.current_amount >= goal.target_amount:
        goal.status = "completed"
        if not was_completed:
            _create_notification(
                db,
                current_user.id,
                "goal_completed",
                f"Goal completed: {goal.title}",
                f"You reached your target of {goal.target_amount:,.2f} for '{goal.title}'!",
                target_tab="goals",
            )

    _create_notification(
        db,
        current_user.id,
        "goal_payment",
        f"Goal payment successful: {goal.title}",
        f"Credited {added:,.2f} toward '{goal.title}'.",
        target_tab="goals",
    )
    db.add(
        GoalLedgerEntry(
            goal_id=goal.id,
            user_id=current_user.id,
            entry_type="deposit",
            amount=added,
            note=payload.note.strip() or "Piggybank top-up",
        )
    )
    db.commit()
    return _build_serialized_goal_response(goal, current_user, db, currency=currency)


@app.post("/api/goals/{goal_id}/trigger-auto-deduct")
def trigger_goal_auto_deduct(
    goal_id: int,
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    if goal.funding_mode != "auto_deduct" or not goal.auto_deduct_authorized:
        raise HTTPException(
            status_code=400,
            detail="Auto-deduct is not authorized on this goal.",
        )
    if goal.current_amount >= goal.target_amount or goal.status != "active":
        raise HTTPException(status_code=400, detail="Goal target is already reached.")

    _execute_goal_auto_deduct(goal, db, date.today())
    db.commit()
    return _build_serialized_goal_response(goal, current_user, db, currency=currency)


@app.post("/api/goals/{goal_id}/withdraw")
def withdraw_from_goal(
    goal_id: int,
    payload: GoalWithdrawRequest,
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    if goal.current_amount <= 0:
        raise HTTPException(status_code=400, detail="No balance available in this goal.")

    is_target_covered = goal.current_amount >= goal.target_amount
    if goal.lock_policy == "locked" and not is_target_covered:
        remaining = round(goal.target_amount - goal.current_amount, 2)
        raise HTTPException(
            status_code=403,
            detail=(
                f"This goal is LOCKED until 100% of the target amount "
                f"({currency}{goal.target_amount:,.2f}) is collected. "
                f"Collect {currency}{remaining:,.2f} more to unlock."
            ),
        )

    if payload.withdraw_all:
        w_amt = round(goal.current_amount, 2)
    elif payload.amount is not None:
        w_amt = round(payload.amount, 2)
        if w_amt > goal.current_amount:
            raise HTTPException(
                status_code=400,
                detail="Withdrawal amount exceeds collected balance.",
            )
    else:
        raise HTTPException(
            status_code=400, detail="Provide a withdrawal amount or set withdraw_all=true."
        )

    goal.current_amount = round(max(0.0, goal.current_amount - w_amt), 2)
    if is_target_covered and goal.current_amount <= 0:
        goal.status = "collected"
        entry_type = "goal_collect"
        default_note = "Collected completed goal funds"
    elif is_target_covered:
        entry_type = "goal_collect"
        default_note = "Partial claim from completed goal"
    else:
        goal.status = "active"
        entry_type = "emergency_withdraw"
        default_note = (
            "Emergency withdrawal (full balance)"
            if payload.withdraw_all
            else "Emergency partial withdrawal"
        )

    db.add(
        GoalLedgerEntry(
            goal_id=goal.id,
            user_id=current_user.id,
            entry_type=entry_type,
            amount=w_amt,
            note=payload.reason.strip() or default_note,
        )
    )
    db.commit()
    return _build_serialized_goal_response(goal, current_user, db, currency=currency)


@app.post("/api/goals/{goal_id}/complete")
def complete_goal(
    goal_id: int,
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    if goal.status == "collected":
        raise HTTPException(status_code=400, detail="Goal is already collected.")

    remaining = round(max(0.0, goal.target_amount - goal.current_amount), 2)
    if remaining > 0:
        goal.current_amount = round(goal.target_amount, 2)
        db.add(
            GoalLedgerEntry(
                goal_id=goal.id,
                user_id=current_user.id,
                entry_type="deposit",
                amount=remaining,
                payment_method="manual",
                note="Completed remaining goal balance",
            )
        )
    was_completed = goal.status == "completed"
    goal.status = "completed"
    if not was_completed:
        _create_notification(
            db,
            current_user.id,
            "goal_completed",
            f"Goal completed: {goal.title}",
            f"Your goal '{goal.title}' ({goal.target_amount:,.2f}) is now 100% completed!",
            target_tab="goals",
        )
    db.commit()
    return _build_serialized_goal_response(goal, current_user, db, currency=currency)


@app.delete("/api/goals/{goal_id}")
def delete_goal(
    goal_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    db.delete(goal)
    db.commit()
    return {"deleted": True}


# -------------------- Routes: AI Chatbot (TF-IDF + Google Gemini LLM) --------------------

def _serialize_chat_message(msg: ChatMessage) -> dict:
    try:
        sources = json.loads(msg.sources_json or "[]")
    except Exception:
        sources = []
    return {
        "id": msg.id,
        "role": msg.role,
        "content": msg.content,
        "mode": msg.mode,
        "model": msg.model,
        "retrieved_sources": sources,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }


@app.get("/api/chat/history")
def get_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .limit(80)
        .all()
    )
    return {
        "messages": [_serialize_chat_message(m) for m in rows],
        "gemini_configured": bool(get_gemini_api_key()),
        "default_model": DEFAULT_GEMINI_MODEL,
        "available_models": list(ALLOWED_GEMINI_MODELS),
    }


@app.post("/api/chat/ask")
def ask_ai_chatbot(
    payload: ChatAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    question = payload.message.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    txs = (
        db.query(
            Transaction.tx_date,
            Transaction.amount,
            Transaction.tx_type,
            Transaction.group_status,
            Transaction.category,
            Transaction.classification_source,
            Transaction.description,
            Transaction.merchant,
            Transaction.tx_time,
        )
        .filter(Transaction.user_id == current_user.id)
        .all()
    )
    categories = db.query(Category).all()
    goals = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id)
        .order_by(SavingsGoal.created_at.desc(), SavingsGoal.id.desc())
        .all()
    )
    prior_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(10)
        .all()
    )
    prior_history = [
        {"role": m.role, "content": m.content}
        for m in reversed(prior_rows)
    ]

    result = generate_chat_response(
        query=question,
        transactions=txs,
        categories=categories,
        user=current_user,
        goals=goals,
        history=prior_history,
        currency=payload.currency,
        model_name=payload.model,
        api_key_override=payload.api_key,
    )

    user_msg = ChatMessage(
        user_id=current_user.id,
        role="user",
        content=question,
        mode="user",
        model="",
        sources_json="[]",
    )
    bot_msg = ChatMessage(
        user_id=current_user.id,
        role="assistant",
        content=result["reply"],
        mode=result["mode"],
        model=result["model"],
        sources_json=json.dumps(result["retrieved_sources"]),
    )
    db.add(user_msg)
    db.add(bot_msg)
    db.commit()
    db.refresh(user_msg)
    db.refresh(bot_msg)

    return {
        "user_message": _serialize_chat_message(user_msg),
        "assistant_message": _serialize_chat_message(bot_msg),
        "mode": result["mode"],
        "model": result["model"],
        "gemini_configured": result["gemini_configured"],
        "gemini_error": result["gemini_error"],
        "retrieved_sources": result["retrieved_sources"],
    }


@app.delete("/api/chat/history")
def clear_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deleted = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == current_user.id)
        .delete()
    )
    db.commit()
    return {"deleted_messages": deleted}


# -------------------- Routes: Real UPI QR & Razorpay AutoPay Payments --------------------

class UpiLinkRequest(BaseModel):
    amount: Optional[float] = Field(default=None, gt=0)
    upi_id: Optional[str] = None
    payee_name: Optional[str] = None
    note: str = Field(default="", max_length=60)


class UpiConfirmRequest(BaseModel):
    amount: float = Field(..., gt=0)
    utr: str = Field(..., min_length=6, max_length=64)
    note: str = Field(default="", max_length=250)


class RazorpayOrderRequest(BaseModel):
    amount: float = Field(..., gt=0)
    key_id: Optional[str] = Field(default=None, max_length=120)
    key_secret: Optional[str] = Field(default=None, max_length=120)


class RazorpayMandateRequest(BaseModel):
    monthly_amount: Optional[float] = Field(default=None, gt=0)
    total_count: Optional[int] = Field(default=None, ge=1, le=120)
    key_id: Optional[str] = Field(default=None, max_length=120)
    key_secret: Optional[str] = Field(default=None, max_length=120)


class RazorpayVerifyRequest(BaseModel):
    razorpay_payment_id: str = Field(..., min_length=4, max_length=120)
    razorpay_signature: str = Field(..., min_length=8, max_length=256)
    razorpay_order_id: Optional[str] = Field(default=None, max_length=120)
    razorpay_subscription_id: Optional[str] = Field(default=None, max_length=120)
    amount: float = Field(..., gt=0)
    key_secret: Optional[str] = Field(default=None, max_length=120)


class RazorpayCancelMandateRequest(BaseModel):
    key_id: Optional[str] = Field(default=None, max_length=120)
    key_secret: Optional[str] = Field(default=None, max_length=120)


def _credit_goal_payment(
    goal: SavingsGoal,
    amount: float,
    payment_method: str,
    payment_ref: str,
    note: str,
    db: Session,
) -> bool:
    clean_ref = (payment_ref or "").strip()
    if clean_ref:
        existing = (
            db.query(GoalLedgerEntry)
            .filter(
                GoalLedgerEntry.goal_id == goal.id,
                GoalLedgerEntry.payment_ref == clean_ref,
            )
            .first()
        )
        if existing:
            return False

    amt = round(float(amount), 2)
    was_completed = goal.status == "completed"
    goal.current_amount = round(goal.current_amount + amt, 2)
    if goal.current_amount >= goal.target_amount:
        goal.status = "completed"
        if not was_completed:
            _create_notification(
                db,
                goal.user_id,
                "goal_completed",
                f"Goal completed: {goal.title}",
                f"Payment pushed '{goal.title}' to 100% ({goal.target_amount:,.2f})!",
                target_tab="goals",
            )
    db.add(
        GoalLedgerEntry(
            goal_id=goal.id,
            user_id=goal.user_id,
            entry_type="auto_deduct" if payment_method == "razorpay_autopay" else "deposit",
            amount=amt,
            payment_method=payment_method,
            payment_ref=clean_ref,
            note=note[:300],
        )
    )
    return True


@app.get("/api/payments/config")
def get_payments_config(
    current_user: User = Depends(get_current_user),
):
    key_id, key_secret, _wh = get_razorpay_credentials()
    plat_upi_id, plat_upi_name = get_platform_upi_config()
    configured = bool(key_id and key_secret)
    effective_upi = plat_upi_id or current_user.savings_upi_id or ""
    return {
        "razorpay_configured": configured,
        "upi_configured": bool(effective_upi),
        "mode": razorpay_mode_label(key_id) if configured else "unconfigured",
        "key_id": key_id if configured else "",
        "savings_upi_id": effective_upi,
        "savings_upi_name": plat_upi_name if plat_upi_id else (current_user.savings_upi_name or current_user.full_name),
    }


@app.post("/api/goals/{goal_id}/upi-link")
def create_goal_upi_link(
    goal_id: int,
    payload: UpiLinkRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    plat_upi_id, plat_upi_name = get_platform_upi_config()
    upi_id = (plat_upi_id or payload.upi_id or current_user.savings_upi_id or "").strip()
    if not upi_id:
        raise HTTPException(
            status_code=400,
            detail="Merchant UPI ID is not configured on the server yet.",
        )

    payee_name = (
        plat_upi_name
        if plat_upi_id
        else (
            payload.payee_name
            or current_user.savings_upi_name
            or f"{current_user.full_name} Vault"
        )
    ).strip()
    amt = payload.amount or _goal_monthly_share(goal) or max(1.0, goal.target_amount - goal.current_amount)
    note = payload.note.strip() or f"Finco Goal: {goal.title[:32]}"

    try:
        upi_uri = build_upi_payment_uri(
            upi_id=upi_id, payee_name=payee_name, amount=amt, note=note
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "goal_id": goal.id,
        "upi_uri": upi_uri,
        "upi_id": upi_id,
        "payee_name": payee_name,
        "amount": round(float(amt), 2),
        "note": note,
    }


@app.post("/api/goals/{goal_id}/upi-confirm")
def confirm_goal_upi_payment(
    goal_id: int,
    payload: UpiConfirmRequest,
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    if goal.status == "collected":
        raise HTTPException(status_code=400, detail="This goal has already been collected.")

    clean_utr = payload.utr.strip()
    dup_req = (
        db.query(GoalPaymentRequest)
        .filter(
            GoalPaymentRequest.utr == clean_utr,
            GoalPaymentRequest.status.in_(["pending", "approved"]),
        )
        .first()
    )
    dup_ledger = (
        db.query(GoalLedgerEntry)
        .filter(
            GoalLedgerEntry.goal_id == goal.id,
            GoalLedgerEntry.payment_ref == clean_utr,
        )
        .first()
    )
    if dup_req or dup_ledger:
        raise HTTPException(
            status_code=400,
            detail=f"UTR/Ref '{clean_utr}' was already submitted or credited.",
        )

    # Queue for Admin Verification — goal balance remains unchanged until Admin approves
    db.add(
        GoalPaymentRequest(
            goal_id=goal.id,
            user_id=current_user.id,
            amount=round(payload.amount, 2),
            utr=clean_utr,
            note=payload.note.strip() or f"UPI QR transfer (UTR: {clean_utr})",
            status="pending",
        )
    )
    _notify_admins(
        db,
        "admin_payment_review",
        f"Goal payment verification received: {goal.title}",
        f"{current_user.full_name} submitted UTR {clean_utr} ({payload.amount:,.2f}) for verification.",
        target_tab="admin",
        exclude_user_id=current_user.id,
    )
    db.commit()
    return _build_serialized_goal_response(goal, current_user, db, currency=currency)


class AdminGoalPaymentReviewRequest(BaseModel):
    admin_note: str = Field(default="", max_length=300)


def _serialize_admin_payment_request(
    req: GoalPaymentRequest, u: Optional[User], g: Optional[SavingsGoal]
) -> dict:
    return {
        "id": req.id,
        "goal_id": req.goal_id,
        "goal_title": g.title if g else f"Goal #{req.goal_id}",
        "goal_target_amount": round(g.target_amount, 2) if g else 0.0,
        "goal_current_amount": round(g.current_amount, 2) if g else 0.0,
        "user_id": req.user_id,
        "user_name": u.full_name if u else "Unknown",
        "user_email": u.email if u else "",
        "amount": round(req.amount, 2),
        "utr": req.utr,
        "note": req.note,
        "status": req.status,
        "admin_note": req.admin_note,
        "created_at": req.created_at.isoformat() if req.created_at else None,
        "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
    }


@app.get("/api/admin/goal-payments")
def admin_list_goal_payments(
    status: str = "all",
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(GoalPaymentRequest)
    status_norm = (status or "all").lower()
    if status_norm in ("pending", "approved", "rejected"):
        query = query.filter(GoalPaymentRequest.status == status_norm)
    rows = query.order_by(GoalPaymentRequest.created_at.desc(), GoalPaymentRequest.id.desc()).limit(100).all()

    user_ids = {r.user_id for r in rows}
    goal_ids = {r.goal_id for r in rows}
    users_map = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}
    goals_map = {g.id: g for g in db.query(SavingsGoal).filter(SavingsGoal.id.in_(goal_ids)).all()} if goal_ids else {}

    pending_count = db.query(GoalPaymentRequest).filter(GoalPaymentRequest.status == "pending").count()
    approved_count = db.query(GoalPaymentRequest).filter(GoalPaymentRequest.status == "approved").count()
    rejected_count = db.query(GoalPaymentRequest).filter(GoalPaymentRequest.status == "rejected").count()

    return {
        "counts": {
            "pending": pending_count,
            "approved": approved_count,
            "rejected": rejected_count,
            "total": pending_count + approved_count + rejected_count,
        },
        "items": [
            _serialize_admin_payment_request(
                r, users_map.get(r.user_id), goals_map.get(r.goal_id)
            )
            for r in rows
        ],
    }


@app.post("/api/admin/goal-payments/{payment_id}/approve")
def admin_approve_goal_payment(
    payment_id: int,
    payload: AdminGoalPaymentReviewRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    req = db.query(GoalPaymentRequest).filter(GoalPaymentRequest.id == payment_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Payment request not found")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail=f"Payment is already {req.status}.")

    goal = db.query(SavingsGoal).filter(SavingsGoal.id == req.goal_id).first()
    if not goal:
        raise HTTPException(status_code=404, detail="Target goal not found")
    if goal.status == "collected":
        raise HTTPException(status_code=400, detail="Goal has already been collected.")

    credited = _credit_goal_payment(
        goal=goal,
        amount=req.amount,
        payment_method="upi_qr",
        payment_ref=req.utr,
        note=f"Admin approved UPI QR (UTR: {req.utr})",
        db=db,
    )
    if not credited:
        raise HTTPException(status_code=400, detail="UTR was already credited to this goal.")

    if goal.payment_provider == "local":
        goal.payment_provider = "upi_qr"
    req.status = "approved"
    req.admin_note = payload.admin_note.strip() or "Verified in receiver UPI statement"
    req.reviewed_by = admin_user.id
    req.reviewed_at = utcnow()
    _create_notification(
        db,
        req.user_id,
        "goal_payment",
        f"Goal payment successful: {goal.title}",
        f"Your UPI payment (UTR {req.utr}) of {req.amount:,.2f} was verified and credited.",
        target_tab="goals",
    )
    _notify_admins(
        db,
        "admin_audit",
        f"UPI payment approved: {goal.title}",
        f"{admin_user.full_name} approved UTR {req.utr} ({req.amount:,.2f}).",
        target_tab="admin",
    )
    db.commit()
    db.refresh(req)
    db.refresh(goal)
    u = db.query(User).filter(User.id == req.user_id).first()
    return _serialize_admin_payment_request(req, u, goal)


@app.post("/api/admin/goal-payments/{payment_id}/reject")
def admin_reject_goal_payment(
    payment_id: int,
    payload: AdminGoalPaymentReviewRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    req = db.query(GoalPaymentRequest).filter(GoalPaymentRequest.id == payment_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Payment request not found")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail=f"Payment is already {req.status}.")

    req.status = "rejected"
    req.admin_note = payload.admin_note.strip() or "UTR not found / payment unverified"
    req.reviewed_by = admin_user.id
    req.reviewed_at = utcnow()
    goal = db.query(SavingsGoal).filter(SavingsGoal.id == req.goal_id).first()
    _create_notification(
        db,
        req.user_id,
        "goal_payment",
        f"Goal payment rejected: {goal.title if goal else 'Goal'}",
        f"Your UPI payment (UTR {req.utr}) was rejected: {req.admin_note}",
        target_tab="goals",
    )
    _notify_admins(
        db,
        "admin_audit",
        f"UPI payment rejected: {goal.title if goal else 'Goal'}",
        f"{admin_user.full_name} rejected UTR {req.utr} ({req.amount:,.2f}).",
        target_tab="admin",
    )
    db.commit()
    db.refresh(req)
    u = db.query(User).filter(User.id == req.user_id).first()
    return _serialize_admin_payment_request(req, u, goal)


@app.post("/api/goals/{goal_id}/razorpay/order")
def create_goal_razorpay_order(
    goal_id: int,
    payload: RazorpayOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    key_id, key_secret, _wh = get_razorpay_credentials(payload.key_id, payload.key_secret)
    try:
        order = create_razorpay_order(
            amount_inr=payload.amount,
            receipt=f"finco_g{goal.id}_{int(utcnow().timestamp())}",
            notes={"goal_id": str(goal.id), "user_id": str(current_user.id)},
            key_id=key_id,
            key_secret=key_secret,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    return {
        "order_id": order["id"],
        "amount": round(float(order["amount"]) / 100.0, 2),
        "amount_paise": order["amount"],
        "currency": order.get("currency", "INR"),
        "key_id": key_id,
        "goal_id": goal.id,
        "goal_title": goal.title,
    }


@app.post("/api/goals/{goal_id}/razorpay/mandate")
def create_goal_razorpay_mandate(
    goal_id: int,
    payload: RazorpayMandateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    monthly_amt = payload.monthly_amount or goal.auto_deduct_amount or _goal_monthly_share(goal)
    if not monthly_amt or monthly_amt <= 0:
        raise HTTPException(status_code=400, detail="Goal has no remaining balance to auto-pay.")

    total_cycles = payload.total_count or max(1, goal.duration_months)
    key_id, key_secret, _wh = get_razorpay_credentials(payload.key_id, payload.key_secret)

    try:
        mandate = create_razorpay_subscription_mandate(
            goal_title=goal.title,
            monthly_amount_inr=monthly_amt,
            total_count=total_cycles,
            notes={"goal_id": str(goal.id), "user_id": str(current_user.id)},
            key_id=key_id,
            key_secret=key_secret,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    goal.payment_provider = "razorpay_autopay"
    goal.gateway_plan_id = mandate["plan_id"]
    goal.gateway_subscription_id = mandate["subscription_id"]
    goal.gateway_mandate_status = mandate.get("status", "created")
    goal.auto_deduct_amount = mandate["monthly_amount"]
    db.commit()

    return {
        "goal_id": goal.id,
        "goal_title": goal.title,
        **mandate,
    }


@app.post("/api/goals/{goal_id}/razorpay/verify-payment")
def verify_goal_razorpay_payment(
    goal_id: int,
    payload: RazorpayVerifyRequest,
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    _key_id, key_secret, _wh = get_razorpay_credentials(None, payload.key_secret)
    if not key_secret:
        raise HTTPException(status_code=400, detail="Razorpay secret is required for verification.")

    if payload.razorpay_subscription_id:
        sign_msg = f"{payload.razorpay_payment_id}|{payload.razorpay_subscription_id}"
        method = "razorpay_autopay"
        note = f"Razorpay UPI AutoPay / Subscription debit ({payload.razorpay_subscription_id})"
    elif payload.razorpay_order_id:
        sign_msg = f"{payload.razorpay_order_id}|{payload.razorpay_payment_id}"
        method = "razorpay_order"
        note = f"Razorpay Checkout deposit ({payload.razorpay_payment_id})"
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide either razorpay_order_id or razorpay_subscription_id.",
        )

    if not verify_razorpay_hmac(sign_msg, payload.razorpay_signature, key_secret):
        raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature.")

    credited = _credit_goal_payment(
        goal=goal,
        amount=payload.amount,
        payment_method=method,
        payment_ref=payload.razorpay_payment_id,
        note=note,
        db=db,
    )
    if payload.razorpay_subscription_id:
        goal.payment_provider = "razorpay_autopay"
        goal.gateway_subscription_id = payload.razorpay_subscription_id
        goal.gateway_mandate_status = "active"
        goal.auto_deduct_authorized = True

    if not credited and not payload.razorpay_subscription_id:
        raise HTTPException(status_code=400, detail="Payment ID already processed.")

    if credited:
        _create_notification(
            db,
            current_user.id,
            "goal_payment",
            f"Goal payment successful: {goal.title}",
            f"Payment of {payload.amount:,.2f} was verified and credited to '{goal.title}'.",
            target_tab="goals",
        )

    db.commit()
    return _build_serialized_goal_response(goal, current_user, db, currency=currency)


@app.post("/api/goals/{goal_id}/razorpay/cancel-mandate")
def cancel_goal_razorpay_mandate(
    goal_id: int,
    payload: RazorpayCancelMandateRequest,
    currency: str = "$",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    if goal.gateway_subscription_id:
        key_id, key_secret, _wh = get_razorpay_credentials(payload.key_id, payload.key_secret)
        if key_id and key_secret:
            try:
                cancel_razorpay_subscription(goal.gateway_subscription_id, key_id, key_secret)
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc))

    goal.gateway_mandate_status = "cancelled"
    db.commit()
    return _build_serialized_goal_response(goal, current_user, db, currency=currency)


@app.post("/api/webhooks/razorpay")
async def razorpay_webhook_handler(
    request: Request,
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature", "")
    _key_id, _key_secret, webhook_secret = get_razorpay_credentials()

    if not webhook_secret:
        raise HTTPException(status_code=400, detail="Webhook secret not configured.")
    if not verify_razorpay_hmac(raw_body.decode("utf-8"), signature, webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid Razorpay webhook signature.")

    event_payload = json.loads(raw_body.decode("utf-8"))
    event_name = event_payload.get("event", "")
    sub_entity = (
        event_payload.get("payload", {}).get("subscription", {}).get("entity") or {}
    )
    pay_entity = (
        event_payload.get("payload", {}).get("payment", {}).get("entity") or {}
    )

    sub_id = sub_entity.get("id")
    if not sub_id and isinstance(pay_entity.get("notes"), dict):
        sub_id = pay_entity["notes"].get("subscription_id")

    goal = None
    if sub_id:
        goal = (
            db.query(SavingsGoal)
            .filter(SavingsGoal.gateway_subscription_id == sub_id)
            .first()
        )
    if not goal and isinstance(sub_entity.get("notes"), dict):
        gid = sub_entity["notes"].get("goal_id")
        if gid and str(gid).isdigit():
            goal = db.query(SavingsGoal).filter(SavingsGoal.id == int(gid)).first()

    if not goal:
        return {"received": True, "matched_goal": False}

    if event_name in ("subscription.charged", "invoice.paid"):
        pay_id = pay_entity.get("id") or f"{sub_id}_{event_payload.get('created_at', '')}"
        amt_inr = round(float(pay_entity.get("amount", 0)) / 100.0, 2)
        if amt_inr <= 0:
            amt_inr = float(goal.auto_deduct_amount or _goal_monthly_share(goal))
        credited = _credit_goal_payment(
            goal=goal,
            amount=amt_inr,
            payment_method="razorpay_autopay",
            payment_ref=str(pay_id),
            note=f"Automated Razorpay UPI AutoPay charge ({event_name})",
            db=db,
        )
        if credited:
            _create_notification(
                db,
                goal.user_id,
                "goal_payment",
                f"Goal payment successful: {goal.title}",
                f"AutoPay payment of {amt_inr:,.2f} was credited to '{goal.title}'.",
                target_tab="goals",
            )
        goal.gateway_mandate_status = "active"
        goal.last_deducted_month = date.today().strftime("%Y-%m")
        db.commit()
    elif event_name == "subscription.activated":
        goal.gateway_mandate_status = "active"
        db.commit()
    elif event_name in ("subscription.cancelled", "subscription.halted"):
        goal.gateway_mandate_status = "cancelled" if "cancelled" in event_name else "paused"
        db.commit()

    return {"received": True, "matched_goal": True, "goal_id": goal.id}


# -------------------- Routes: Data Backup, Recovery & Snapshots --------------------

@app.get("/api/backup/snapshots")
def list_backup_snapshots(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snaps = (
        db.query(TransactionBackupSnapshot)
        .filter(TransactionBackupSnapshot.user_id == current_user.id)
        .order_by(
            TransactionBackupSnapshot.created_at.desc(),
            TransactionBackupSnapshot.id.desc(),
        )
        .all()
    )
    return {
        "snapshots": [
            {
                "id": s.id,
                "reason": s.reason,
                "row_count": s.row_count,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in snaps
        ]
    }


def _restore_tx_items(
    items: list,
    user: User,
    db: Session,
    batch_label: str,
    replace_existing: bool = False,
) -> tuple:
    if replace_existing:
        db.query(Transaction).filter(Transaction.user_id == user.id).delete()
        db.query(UploadBatch).filter(UploadBatch.user_id == user.id).delete()

    existing_rows = (
        db.query(
            Transaction.tx_date,
            Transaction.tx_time,
            Transaction.amount,
            Transaction.tx_type,
            Transaction.description,
        )
        .filter(Transaction.user_id == user.id)
        .all()
    )
    existing_counts = Counter(
        _tx_dedup_key(r.tx_date, r.tx_time, r.amount, r.tx_type, r.description)
        for r in existing_rows
    )
    consumed_counts: Counter = Counter()
    to_insert = []
    skipped = 0
    now_ts = utcnow()

    batch = UploadBatch(user_id=user.id, filename=batch_label)
    db.add(batch)
    db.flush()

    for raw in items:
        try:
            tx_date_obj = (
                date.fromisoformat(str(raw["tx_date"])[:10])
                if raw.get("tx_date")
                else date.today()
            )
            amt = abs(float(raw.get("amount", 0) or 0))
            if amt <= 0:
                continue
        except (ValueError, TypeError):
            continue

        tx_time = str(raw.get("tx_time") or "")[:12]
        tx_type = str(raw.get("tx_type") or "debit").lower()
        desc = str(raw.get("description") or "").strip()
        if not desc:
            continue

        d_key = _tx_dedup_key(tx_date_obj, tx_time, amt, tx_type, desc)
        if consumed_counts[d_key] < existing_counts[d_key]:
            consumed_counts[d_key] += 1
            skipped += 1
            continue

        group_status = str(raw.get("group_status") or "uncategorised")
        if group_status not in ("categorised", "uncategorised"):
            group_status = "uncategorised"

        to_insert.append(
            {
                "user_id": user.id,
                "batch_id": batch.id,
                "tx_date": tx_date_obj,
                "tx_time": tx_time,
                "description": desc,
                "merchant": str(raw.get("merchant") or ""),
                "amount": amt,
                "tx_type": tx_type,
                "group_status": group_status,
                "predicted_category": str(raw.get("predicted_category") or "Uncategorised"),
                "category": str(raw.get("category") or "Uncategorised"),
                "confidence": float(raw.get("confidence") or 0.0),
                "classification_source": str(raw.get("classification_source") or "backup_restore"),
                "user_notes": str(raw.get("user_notes") or ""),
                "created_at": now_ts,
                "updated_at": now_ts,
            }
        )

    if not to_insert:
        db.delete(batch)
        db.flush()
        return 0, skipped

    for start in range(0, len(to_insert), 10000):
        db.bulk_insert_mappings(Transaction, to_insert[start : start + 10000])

    batch.total_rows = len(to_insert)
    batch.categorised_count = sum(1 for r in to_insert if r["group_status"] == "categorised")
    batch.uncategorised_count = len(to_insert) - batch.categorised_count
    return len(to_insert), skipped


@app.post("/api/backup/snapshots/{snapshot_id}/restore")
def restore_snapshot(
    snapshot_id: int,
    mode: str = Query("merge"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snap = (
        db.query(TransactionBackupSnapshot)
        .filter(
            TransactionBackupSnapshot.id == snapshot_id,
            TransactionBackupSnapshot.user_id == current_user.id,
        )
        .first()
    )
    if not snap:
        raise HTTPException(status_code=404, detail="Backup snapshot not found")

    try:
        items = json.loads(snap.payload_json)
    except Exception:
        items = []

    restored_count, skipped = _restore_tx_items(
        items=items,
        user=current_user,
        db=db,
        batch_label=f"Snapshot #{snap.id} Restore",
        replace_existing=(mode.strip().lower() == "replace"),
    )
    _create_notification(
        db,
        current_user.id,
        "statement_upload",
        "Backup data restored",
        f"Restored {restored_count} transaction(s) from Snapshot #{snap.id}.",
        target_tab="transactions",
    )
    db.commit()
    return {
        "restored_transactions": restored_count,
        "skipped_duplicates": skipped,
        "snapshot_id": snap.id,
    }


@app.get("/api/backup/export")
def export_user_backup_json(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id)
        .order_by(Transaction.tx_date.asc(), Transaction.id.asc())
        .all()
    )
    rules = (
        db.query(VendorRule)
        .filter(VendorRule.user_id == current_user.id)
        .order_by(VendorRule.id.asc())
        .all()
    )
    goals = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id)
        .order_by(SavingsGoal.id.asc())
        .all()
    )

    payload = {
        "schema": "finco_backup_v1",
        "exported_at": utcnow().isoformat(),
        "user": {
            "email": current_user.email,
            "full_name": current_user.full_name,
            "monthly_income_override": current_user.monthly_income_override,
            "existing_monthly_emi": current_user.existing_monthly_emi,
        },
        "vendor_rules": [
            {
                "vendor_signature": r.vendor_signature,
                "sample_description": r.sample_description,
                "category": r.category,
            }
            for r in rules
        ],
        "transactions": [_serialize_tx(tx) for tx in txs],
        "goals": [
            {
                "title": g.title,
                "target_amount": g.target_amount,
                "current_amount": g.current_amount,
                "period_type": g.period_type,
                "duration_months": g.duration_months,
                "funding_mode": g.funding_mode,
                "deduction_day": g.deduction_day,
                "auto_deduct_amount": g.auto_deduct_amount,
                "lock_policy": g.lock_policy,
                "status": g.status,
                "ledger_entries": [
                    {
                        "entry_type": le.entry_type,
                        "amount": le.amount,
                        "note": le.note,
                        "payment_method": le.payment_method,
                        "payment_ref": le.payment_ref,
                    }
                    for le in g.ledger_entries
                ],
            }
            for g in goals
        ],
    }
    stamp = date.today().strftime("%Y%m%d")
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="finco_backup_{stamp}.json"'
        },
    )


@app.get("/api/backup/export-csv")
def export_user_transactions_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id)
        .order_by(Transaction.tx_date.asc(), Transaction.id.asc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "tx_date",
            "tx_time",
            "description",
            "merchant",
            "amount",
            "tx_type",
            "group_status",
            "category",
            "confidence",
            "classification_source",
            "user_notes",
        ]
    )
    for tx in txs:
        writer.writerow(
            [
                tx.tx_date.isoformat(),
                tx.tx_time or "",
                tx.description,
                tx.merchant,
                round(tx.amount, 2),
                tx.tx_type,
                tx.group_status,
                tx.category,
                round(tx.confidence, 4),
                tx.classification_source,
                tx.user_notes or "",
            ]
        )
    stamp = date.today().strftime("%Y%m%d")
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="finco_transactions_{stamp}.csv"'
        },
    )


@app.post("/api/backup/restore")
async def restore_from_json_backup(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON backup file: {exc}")

    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="Backup root must be a JSON object")

    tx_items = data.get("transactions") or []
    rule_items = data.get("vendor_rules") or []
    goal_items = data.get("goals") or []

    restored_rules = 0
    existing_sigs = {
        r.vendor_signature
        for r in db.query(VendorRule.vendor_signature)
        .filter(VendorRule.user_id == current_user.id)
        .all()
    }
    for rule in rule_items:
        sig = str(rule.get("vendor_signature") or "").strip().lower()
        cat = str(rule.get("category") or "").strip()
        if sig and cat and sig not in existing_sigs:
            db.add(
                VendorRule(
                    user_id=current_user.id,
                    vendor_signature=sig,
                    sample_description=str(rule.get("sample_description") or "")[:500],
                    category=cat[:80],
                )
            )
            existing_sigs.add(sig)
            restored_rules += 1

    restored_txs, skipped_txs = _restore_tx_items(
        items=tx_items,
        user=current_user,
        db=db,
        batch_label=f"Backup Restore ({file.filename or 'backup.json'})",
        replace_existing=False,
    )

    existing_goal_titles = {
        g.title.strip().lower()
        for g in db.query(SavingsGoal.title)
        .filter(SavingsGoal.user_id == current_user.id)
        .all()
    }
    restored_goals = 0
    for g in goal_items:
        title = str(g.get("title") or "").strip()
        if not title or title.lower() in existing_goal_titles:
            continue
        goal = SavingsGoal(
            user_id=current_user.id,
            title=title[:120],
            target_amount=max(1.0, float(g.get("target_amount") or 100.0)),
            current_amount=max(0.0, float(g.get("current_amount") or 0.0)),
            period_type=str(g.get("period_type") or "yearly")[:20],
            duration_months=max(1, int(g.get("duration_months") or 12)),
            funding_mode=str(g.get("funding_mode") or "piggybank")[:25],
            deduction_day=g.get("deduction_day"),
            auto_deduct_amount=g.get("auto_deduct_amount"),
            lock_policy=str(g.get("lock_policy") or "emergency_flexible")[:30],
            status=str(g.get("status") or "active")[:25],
        )
        db.add(goal)
        db.flush()
        for le in g.get("ledger_entries") or []:
            db.add(
                GoalLedgerEntry(
                    goal_id=goal.id,
                    user_id=current_user.id,
                    entry_type=str(le.get("entry_type") or "contribution")[:30],
                    amount=float(le.get("amount") or 0.0),
                    note=str(le.get("note") or "")[:300],
                    payment_method=str(le.get("payment_method") or "backup_restore")[:30],
                    payment_ref=str(le.get("payment_ref") or "")[:120],
                )
            )
        existing_goal_titles.add(title.lower())
        restored_goals += 1

    _create_notification(
        db,
        current_user.id,
        "statement_upload",
        "Backup data restored",
        f"Restored {restored_txs} transaction(s) and {restored_goals} goal(s) from backup.",
        target_tab="transactions",
    )
    db.commit()
    return {
        "restored_transactions": restored_txs,
        "skipped_duplicate_transactions": skipped_txs,
        "restored_rules": restored_rules,
        "restored_goals": restored_goals,
    }


@app.get("/api/admin/backup/platform-export")
def download_super_admin_platform_backup(
    super_admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id.asc()).all()
    categories = db.query(Category).order_by(Category.id.asc()).all()
    goals = db.query(SavingsGoal).order_by(SavingsGoal.id.asc()).all()
    pay_reqs = db.query(GoalPaymentRequest).order_by(GoalPaymentRequest.id.asc()).all()
    inquiries = db.query(SupportInquiry).order_by(SupportInquiry.id.asc()).all()
    payload = {
        "exported_at": utcnow().isoformat(),
        "exported_by": super_admin.email,
        "database_backend": "sqlite" if IS_SQLITE else "postgresql",
        "counts": {
            "users": len(users),
            "categories": len(categories),
            "transactions": db.query(Transaction).count(),
            "goals": len(goals),
            "goal_payment_requests": len(pay_reqs),
            "support_inquiries": len(inquiries),
        },
        "users": [_serialize_user(u) for u in users],
        "categories": [
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "keywords": c.keywords,
                "is_essential": c.is_essential,
                "color": c.color,
            }
            for c in categories
        ],
        "goals": [
            {
                "id": g.id,
                "user_id": g.user_id,
                "title": g.title,
                "target_amount": g.target_amount,
                "current_amount": g.current_amount,
                "status": g.status,
                "funding_mode": g.funding_mode,
                "lock_policy": g.lock_policy,
            }
            for g in goals
        ],
        "goal_payment_requests": [
            {
                "id": r.id,
                "goal_id": r.goal_id,
                "user_id": r.user_id,
                "amount": r.amount,
                "utr": r.utr,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in pay_reqs
        ],
        "support_inquiries": [
            {
                "id": s.id,
                "user_id": s.user_id,
                "name": s.name,
                "email": s.email,
                "category": s.category,
                "subject": s.subject,
                "status": s.status,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in inquiries
        ],
    }
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="finco_platform_backup_{stamp}.json"'
        },
    )


@app.get("/api/admin/backup/database")
def download_admin_database_backup(
    super_admin: User = Depends(require_super_admin),
):
    if not IS_SQLITE:
        raise HTTPException(
            status_code=400,
            detail="Direct .db file backup is only available on SQLite. Use Profile JSON/CSV export or pgAdmin Backup for PostgreSQL.",
        )
    db_path = DATA_DIR / "finance_app.db"
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Database file not found")

    fd, tmp_path = tempfile.mkstemp(prefix="finco_db_backup_", suffix=".db")
    os.close(fd)
    src_conn = sqlite3.connect(str(db_path))
    dst_conn = sqlite3.connect(tmp_path)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return FileResponse(
        path=tmp_path,
        filename=f"finco_db_backup_{stamp}.db",
        media_type="application/octet-stream",
        background=BackgroundTask(lambda p: os.path.exists(p) and os.remove(p), tmp_path),
    )


# -------------------- Help, FAQ & Support Inquiries --------------------


class SupportInquiryCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=3, max_length=255)
    category: str = Field(default="General", max_length=60)
    subject: str = Field(..., min_length=2, max_length=200)
    message: str = Field(..., min_length=5, max_length=4000)


class AdminInquiryUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(open|in_progress|resolved)$")
    admin_reply: str = Field(default="", max_length=2000)


def _serialize_support_inquiry(
    inq: SupportInquiry, user_obj: Optional[User] = None
) -> dict:
    return {
        "id": inq.id,
        "user_id": inq.user_id,
        "account_type": "registered" if inq.user_id else "guest",
        "user_role": user_obj.role if user_obj else None,
        "name": inq.name,
        "email": inq.email,
        "category": inq.category,
        "subject": inq.subject,
        "message": inq.message,
        "status": inq.status,
        "admin_reply": inq.admin_reply or "",
        "reviewed_by": inq.reviewed_by,
        "reviewed_at": inq.reviewed_at.isoformat() if inq.reviewed_at else None,
        "created_at": inq.created_at.isoformat() if inq.created_at else None,
    }


@app.post("/api/support/inquiries", status_code=201)
def submit_support_inquiry(
    payload: SupportInquiryCreateRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    clean_email = payload.email.strip().lower()
    if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    inq = SupportInquiry(
        user_id=current_user.id if current_user else None,
        name=payload.name.strip(),
        email=clean_email,
        category=(payload.category or "General").strip()[:60],
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        status="open",
        admin_reply="",
    )
    db.add(inq)
    db.flush()
    _notify_admins(
        db,
        "inquiry_new",
        f"New inquiry: {inq.subject}",
        f"From {inq.name} ({inq.email}) • Topic: {inq.category}",
        target_tab="admin",
        exclude_user_id=current_user.id if current_user else None,
    )
    db.commit()
    db.refresh(inq)
    return _serialize_support_inquiry(inq, current_user)


@app.get("/api/support/inquiries/mine")
def list_my_support_inquiries(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(SupportInquiry)
        .filter(
            (SupportInquiry.user_id == current_user.id)
            | (func.lower(SupportInquiry.email) == current_user.email.lower())
        )
        .order_by(SupportInquiry.created_at.desc(), SupportInquiry.id.desc())
        .limit(50)
        .all()
    )
    return {"items": [_serialize_support_inquiry(r, current_user) for r in rows]}


@app.get("/api/admin/inquiries")
def admin_list_support_inquiries(
    status: str = "all",
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(SupportInquiry)
    status_norm = (status or "all").lower()
    if status_norm in ("open", "in_progress", "resolved"):
        query = query.filter(SupportInquiry.status == status_norm)
    rows = (
        query.order_by(SupportInquiry.created_at.desc(), SupportInquiry.id.desc())
        .limit(150)
        .all()
    )

    user_ids = {r.user_id for r in rows if r.user_id}
    users_map = (
        {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}
        if user_ids
        else {}
    )

    open_count = db.query(SupportInquiry).filter(SupportInquiry.status == "open").count()
    in_progress_count = (
        db.query(SupportInquiry).filter(SupportInquiry.status == "in_progress").count()
    )
    resolved_count = (
        db.query(SupportInquiry).filter(SupportInquiry.status == "resolved").count()
    )

    return {
        "counts": {
            "open": open_count,
            "in_progress": in_progress_count,
            "resolved": resolved_count,
            "total": open_count + in_progress_count + resolved_count,
        },
        "items": [
            _serialize_support_inquiry(r, users_map.get(r.user_id)) for r in rows
        ],
    }


@app.patch("/api/admin/inquiries/{inquiry_id}")
def admin_update_support_inquiry(
    inquiry_id: int,
    payload: AdminInquiryUpdateRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    inq = db.query(SupportInquiry).filter(SupportInquiry.id == inquiry_id).first()
    if not inq:
        raise HTTPException(status_code=404, detail="Inquiry not found")

    inq.status = payload.status
    if payload.admin_reply is not None:
        inq.admin_reply = payload.admin_reply.strip()
    inq.reviewed_by = admin_user.id
    inq.reviewed_at = utcnow()
    status_label = inq.status.replace("_", " ").title()
    target_user_id = inq.user_id
    if not target_user_id and inq.email:
        matched_user = (
            db.query(User.id)
            .filter(func.lower(User.email) == inq.email.strip().lower())
            .first()
        )
        if matched_user:
            target_user_id = matched_user[0]
    if target_user_id:
        reply_snippet = (
            f"Admin reply: {inq.admin_reply}"
            if inq.admin_reply
            else f"Your inquiry status was updated to {status_label}."
        )
        _create_notification(
            db,
            target_user_id,
            "inquiry_update",
            f"FAQ / Inquiry answer received: {inq.subject}",
            reply_snippet,
            target_tab="help",
        )
    _notify_admins(
        db,
        "admin_audit",
        f"Inquiry {status_label}: {inq.subject}",
        f"{admin_user.full_name} updated inquiry from {inq.name} to {status_label}.",
        target_tab="admin",
    )
    db.commit()
    db.refresh(inq)
    user_obj = (
        db.query(User).filter(User.id == inq.user_id).first() if inq.user_id else None
    )
    return _serialize_support_inquiry(inq, user_obj)


# -------------------- Notifications --------------------


@app.get("/api/notifications")
def list_notifications(
    limit: int = Query(40, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if _emit_goal_payment_reminders(db, current_user):
        db.commit()

    scope_filter = _notification_scope_filter(current_user)
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, scope_filter)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .all()
    )
    unread_count = (
        db.query(Notification)
        .filter(
            Notification.user_id == current_user.id,
            scope_filter,
            Notification.is_read == False,  # noqa: E712
        )
        .count()
    )
    return {
        "unread_count": unread_count,
        "items": [_serialize_notification(n) for n in rows],
    }


@app.patch("/api/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope_filter = _notification_scope_filter(current_user)
    notif = (
        db.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
            scope_filter,
        )
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    if not notif.is_read:
        notif.is_read = True
        db.commit()
        db.refresh(notif)
    unread_count = (
        db.query(Notification)
        .filter(
            Notification.user_id == current_user.id,
            scope_filter,
            Notification.is_read == False,  # noqa: E712
        )
        .count()
    )
    return {"unread_count": unread_count, "item": _serialize_notification(notif)}


@app.post("/api/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope_filter = _notification_scope_filter(current_user)
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        scope_filter,
        Notification.is_read == False,  # noqa: E712
    ).update({Notification.is_read: True}, synchronize_session=False)
    db.commit()
    return {"unread_count": 0}


@app.delete("/api/notifications/clear")
def clear_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope_filter = _notification_scope_filter(current_user)
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        scope_filter,
    ).delete(synchronize_session=False)
    db.commit()
    return {"unread_count": 0}


FRONTEND_DIST_DIR = (BASE_DIR.parent / "frontend" / "dist").resolve()
if (FRONTEND_DIST_DIR / "index.html").is_file():
    if (FRONTEND_DIST_DIR / "assets").is_dir():
        app.mount(
            "/assets",
            StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")),
            name="frontend-assets",
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa_frontend(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API route not found")
        if full_path:
            candidate = (FRONTEND_DIST_DIR / full_path).resolve()
            if candidate.is_relative_to(FRONTEND_DIST_DIR) and candidate.is_file():
                return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))
