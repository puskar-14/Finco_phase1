import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    event,
    inspect,
    text,
)
from dotenv import load_dotenv
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)

DATA_DIR = Path(os.environ.get("FINAI_DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)

_raw_db_url = (os.environ.get("DATABASE_URL") or "").strip()
if _raw_db_url.startswith("postgres://"):
    _raw_db_url = "postgresql://" + _raw_db_url[len("postgres://") :]

SQLALCHEMY_DATABASE_URL = _raw_db_url or f"sqlite:///{DATA_DIR / 'finance_app.db'}"
IS_SQLITE = SQLALCHEMY_DATABASE_URL.startswith("sqlite")

if IS_SQLITE:
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.execute("PRAGMA cache_size=-65536")
        cursor.close()
else:
    engine = create_engine(SQLALCHEMY_DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="user", nullable=False)  # "admin" or "user"
    monthly_income_override = Column(Float, nullable=True)
    existing_monthly_emi = Column(Float, default=0.0, nullable=False)
    savings_upi_id = Column(String(120), default="", nullable=False)
    savings_upi_name = Column(String(120), default="", nullable=False)
    token_version = Column(Integer, default=1, nullable=False)
    recovery_code_hash = Column(String(255), default="", nullable=False)
    two_factor_enabled = Column(Boolean, default=False, nullable=False)
    otp_code_hash = Column(String(255), default="", nullable=False)
    otp_purpose = Column(String(30), default="", nullable=False)
    otp_expires_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    transactions = relationship(
        "Transaction", back_populates="user", cascade="all, delete-orphan"
    )
    batches = relationship(
        "UploadBatch", back_populates="user", cascade="all, delete-orphan"
    )
    vendor_rules = relationship(
        "VendorRule", back_populates="user", cascade="all, delete-orphan"
    )
    goals = relationship(
        "SavingsGoal", back_populates="user", cascade="all, delete-orphan"
    )
    chat_messages = relationship(
        "ChatMessage", back_populates="user", cascade="all, delete-orphan"
    )


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(80), unique=True, index=True, nullable=False)
    description = Column(String(255), default="", nullable=False)
    keywords = Column(Text, default="", nullable=False)
    is_essential = Column(Boolean, default=False, nullable=False)
    color = Column(String(20), default="#6366f1", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class UploadBatch(Base):
    __tablename__ = "upload_batches"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    filename = Column(String(255), nullable=False)
    total_rows = Column(Integer, default=0, nullable=False)
    categorised_count = Column(Integer, default=0, nullable=False)
    uncategorised_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    user = relationship("User", back_populates="batches")
    transactions = relationship(
        "Transaction", back_populates="batch", cascade="all, delete-orphan"
    )


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    batch_id = Column(Integer, ForeignKey("upload_batches.id"), nullable=True)
    tx_date = Column(Date, index=True, nullable=False)
    tx_time = Column(String(12), default="", nullable=False)
    description = Column(String(500), nullable=False)
    merchant = Column(String(200), default="", nullable=False)
    amount = Column(Float, nullable=False)
    tx_type = Column(String(20), default="debit", nullable=False)  # "debit" or "credit"
    group_status = Column(
        String(30), default="uncategorised", index=True, nullable=False
    )  # "categorised" or "uncategorised"
    predicted_category = Column(String(80), nullable=True)
    category = Column(String(80), nullable=True)
    confidence = Column(Float, default=0.0, nullable=False)
    classification_source = Column(
        String(40), default="ml_model", nullable=False
    )  # "ml_model", "user_classified", "admin_rule"
    user_notes = Column(String(300), default="", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="transactions")
    batch = relationship("UploadBatch", back_populates="transactions")

    __table_args__ = (
        Index("ix_tx_user_date", "user_id", "tx_date"),
        Index("ix_tx_user_datetime", "user_id", "tx_date", "tx_time"),
        Index("ix_tx_user_group_date", "user_id", "group_status", "tx_date"),
    )


class VendorRule(Base):
    __tablename__ = "vendor_rules"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    vendor_signature = Column(String(255), index=True, nullable=False)
    sample_description = Column(String(500), default="", nullable=False)
    category = Column(String(80), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="vendor_rules")

    __table_args__ = (
        Index("ix_vendor_rule_user_sig", "user_id", "vendor_signature", unique=True),
    )


class MLModelMetadata(Base):
    __tablename__ = "ml_model_metadata"

    id = Column(Integer, primary_key=True, index=True)
    version = Column(String(40), nullable=False)
    accuracy = Column(Float, nullable=False)
    training_samples = Column(Integer, nullable=False)
    user_feedback_samples = Column(Integer, default=0, nullable=False)
    confidence_threshold = Column(Float, default=0.45, nullable=False)
    categories_json = Column(Text, default="[]", nullable=False)
    trained_at = Column(DateTime, default=utcnow, nullable=False)


class SavingsGoal(Base):
    __tablename__ = "savings_goals"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    title = Column(String(120), nullable=False)
    target_amount = Column(Float, nullable=False)
    current_amount = Column(Float, default=0.0, nullable=False)
    period_type = Column(
        String(20), default="yearly", nullable=False
    )  # "monthly", "quarterly", "yearly", "custom"
    duration_months = Column(Integer, default=12, nullable=False)
    target_date = Column(Date, nullable=True)
    funding_mode = Column(
        String(25), default="piggybank", nullable=False
    )  # "auto_deduct" or "piggybank"
    deduction_day = Column(Integer, nullable=True)  # 1..28 for monthly auto-deduct
    auto_deduct_authorized = Column(Boolean, default=False, nullable=False)
    auto_deduct_amount = Column(Float, nullable=True)
    next_deduction_date = Column(Date, nullable=True)
    last_deducted_month = Column(String(7), nullable=True)  # YYYY-MM
    lock_policy = Column(
        String(30), default="emergency_flexible", nullable=False
    )  # "emergency_flexible" or "locked"
    payment_provider = Column(
        String(30), default="local", nullable=False
    )  # "local", "upi_qr", "razorpay_autopay"
    gateway_plan_id = Column(String(80), nullable=True)
    gateway_subscription_id = Column(String(80), nullable=True)
    gateway_mandate_status = Column(
        String(30), default="none", nullable=False
    )  # "none", "created", "active", "cancelled"
    status = Column(
        String(25), default="active", nullable=False
    )  # "active", "completed", "collected"
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="goals")
    ledger_entries = relationship(
        "GoalLedgerEntry",
        back_populates="goal",
        cascade="all, delete-orphan",
        order_by="desc(GoalLedgerEntry.created_at), desc(GoalLedgerEntry.id)",
    )
    payment_requests = relationship(
        "GoalPaymentRequest",
        back_populates="goal",
        cascade="all, delete-orphan",
        order_by="desc(GoalPaymentRequest.created_at), desc(GoalPaymentRequest.id)",
    )


class GoalLedgerEntry(Base):
    __tablename__ = "goal_ledger_entries"

    id = Column(Integer, primary_key=True, index=True)
    goal_id = Column(Integer, ForeignKey("savings_goals.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    entry_type = Column(
        String(30), nullable=False
    )  # "deposit", "auto_deduct", "emergency_withdraw", "goal_collect"
    amount = Column(Float, nullable=False)
    payment_method = Column(
        String(30), default="manual", nullable=False
    )  # "manual", "upi_qr", "razorpay_autopay", "razorpay_order", "auto_deduct"
    payment_ref = Column(String(120), default="", nullable=False)
    note = Column(String(300), default="", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    goal = relationship("SavingsGoal", back_populates="ledger_entries")


class GoalPaymentRequest(Base):
    __tablename__ = "goal_payment_requests"

    id = Column(Integer, primary_key=True, index=True)
    goal_id = Column(Integer, ForeignKey("savings_goals.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    amount = Column(Float, nullable=False)
    utr = Column(String(64), index=True, nullable=False)
    note = Column(String(300), default="", nullable=False)
    status = Column(
        String(20), default="pending", index=True, nullable=False
    )  # "pending", "approved", "rejected"
    admin_note = Column(String(300), default="", nullable=False)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    goal = relationship("SavingsGoal", back_populates="payment_requests")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    role = Column(String(20), nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    mode = Column(String(40), default="gemini_tfidf_rag", nullable=False)
    model = Column(String(64), default="", nullable=False)
    sources_json = Column(Text, default="[]", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    user = relationship("User", back_populates="chat_messages")


class TransactionBackupSnapshot(Base):
    __tablename__ = "transaction_backup_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    reason = Column(String(60), default="manual_reset", nullable=False)
    row_count = Column(Integer, default=0, nullable=False)
    payload_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class SupportInquiry(Base):
    __tablename__ = "support_inquiries"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), index=True, nullable=False)
    category = Column(String(60), default="General", nullable=False)
    subject = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(
        String(25), default="open", index=True, nullable=False
    )  # "open", "in_progress", "resolved"
    admin_reply = Column(Text, default="", nullable=False)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    kind = Column(String(40), default="info", nullable=False)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    target_tab = Column(String(40), default="overview", nullable=False)
    is_read = Column(Boolean, default=False, index=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_column(
    conn, table: str, column: str, ddl: str, col_cache: Optional[dict] = None
) -> None:
    if col_cache is not None:
        if table not in col_cache:
            col_cache[table] = {col["name"] for col in inspect(conn).get_columns(table)}
        cols = col_cache[table]
    else:
        cols = {col["name"] for col in inspect(conn).get_columns(table)}
    if column not in cols:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        cols.add(column)


def init_db():
    Base.metadata.create_all(bind=engine)
    col_cache: dict = {}
    with engine.begin() as conn:
        _ensure_column(conn, "transactions", "tx_time", "VARCHAR(12) NOT NULL DEFAULT ''", col_cache)
        _ensure_column(conn, "users", "savings_upi_id", "VARCHAR(120) NOT NULL DEFAULT ''", col_cache)
        _ensure_column(conn, "users", "savings_upi_name", "VARCHAR(120) NOT NULL DEFAULT ''", col_cache)
        _ensure_column(conn, "users", "token_version", "INTEGER NOT NULL DEFAULT 1", col_cache)
        _ensure_column(conn, "users", "recovery_code_hash", "VARCHAR(255) NOT NULL DEFAULT ''", col_cache)
        _ensure_column(conn, "users", "two_factor_enabled", "BOOLEAN NOT NULL DEFAULT FALSE", col_cache)
        _ensure_column(conn, "users", "otp_code_hash", "VARCHAR(255) NOT NULL DEFAULT ''", col_cache)
        _ensure_column(conn, "users", "otp_purpose", "VARCHAR(30) NOT NULL DEFAULT ''", col_cache)
        _ensure_column(conn, "users", "otp_expires_at", "TIMESTAMP", col_cache)
        _ensure_column(conn, "savings_goals", "payment_provider", "VARCHAR(30) NOT NULL DEFAULT 'local'", col_cache)
        _ensure_column(conn, "savings_goals", "gateway_plan_id", "VARCHAR(80)", col_cache)
        _ensure_column(conn, "savings_goals", "gateway_subscription_id", "VARCHAR(80)", col_cache)
        _ensure_column(conn, "savings_goals", "gateway_mandate_status", "VARCHAR(30) NOT NULL DEFAULT 'none'", col_cache)
        _ensure_column(conn, "goal_ledger_entries", "payment_method", "VARCHAR(30) NOT NULL DEFAULT 'manual'", col_cache)
        _ensure_column(conn, "goal_ledger_entries", "payment_ref", "VARCHAR(120) NOT NULL DEFAULT ''", col_cache)
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_tx_user_date ON transactions (user_id, tx_date)"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_tx_user_datetime ON transactions (user_id, tx_date, tx_time)"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_tx_user_group_date ON transactions (user_id, group_status, tx_date)"
            )
        )
