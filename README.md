# Finco Phase 1 — Personal Finance Health Coach

A full-stack personal finance management, expense analytics, goal-saving, and multi-role administration platform built with **FastAPI + scikit-learn + PostgreSQL (Neon / local Postgres with SQLite fallback)** on the backend and **React + Vite + Tailwind CSS + Recharts** on the frontend.

Finco automates bank and UPI statement classification, separates **Monthly Income** from **Avg Monthly Income**, calculates a real-time **0–100 AI Score** and loan eligibility, manages **UPI QR / Razorpay** savings vaults with admin verification, provides an **Ask AI** assistant, and enforces role-separated workflows across **User**, **Admin**, and **Super Admin** accounts.

---

## Table of Contents

- [Implemented Features & How They Work](#implemented-features--how-they-work)
- [Core Application Workflows](#core-application-workflows)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Project Structure](#project-structure)
- [Database Schema](#database-schema)
- [API Reference](#api-reference)
- [Environment Configuration](#environment-configuration)
- [Cloud Deployment (Docker, Render, Cloud Run & Neon)](#cloud-deployment-docker-render-cloud-run--neon)
- [Running Locally & Testing](#running-locally--testing)

---

## Implemented Features & How They Work

### 1. Multi-Role Access Control (`user`, `admin`, `super_admin`)
- **User (`user`):** Full personal workspace with **Home**, **Dashboard**, **Transactions**, **Graphs & Spend**, **Goals**, **AI Score**, **Ask AI**, **Help & FAQ**, **Notifications**, personal JSON/CSV backups, pre-reset snapshots, and two-step permanent account deletion (`delete` confirmation).
- **Admin (`admin`):** Focused operational workspace (**Home**, **Dashboard**, **Ask AI**—personal finance tabs, Summary modal, and Help & FAQ form are removed). Verifies user Goal UPI QR payments, answers Support & FAQ inquiries, manages spending categories/keywords, retrains the ML classifier, and views a read-only user directory.
- **Super Admin (`super_admin` — `finco@superadmin.in`):** Shares all Admin capabilities and holds exclusive governance permissions (`require_super_admin`) to **create** new Admins/Users, **promote/revoke** Admin roles (immediately invalidating old JWT sessions via `token_version`), **enable/disable** accounts, **permanently delete** Admin or User accounts, and export a **Platform Disaster-Recovery Backup (JSON)**. *(Hidden from the login page's quick-demo cards for security; signs in through the standard form.)*

### 2. Authentication, Google Sign-In, Email OTP 2FA & Security
- **Email + Password Auth (`auth.py`):** PBKDF2-HMAC-SHA256 password hashing (120,000 iterations + per-user random salt) and `HS256` JWT bearer tokens (`168h` TTL) with `token_version` session revocation (**Logout All Devices**).
- **Google Sign-In (`AuthView.jsx`, `main.py`):** Integrates Google Identity Services (`https://accounts.google.com/gsi/client`) on both Login and Sign Up tabs. Backend `verify_google_id_token` verifies the token via `oauth2.googleapis.com/tokeninfo` (`aud == GOOGLE_CLIENT_ID`, trusted Google issuer, verified email) and links existing accounts or creates new `user` accounts while respecting 2FA if enabled.
- **Email OTP Two-Factor Authentication (`ProfileModal.jsx`, `AuthView.jsx`):** Users activate or disable 2FA inside **Profile → Password & Sessions** by re-entering their registered email address (`confirm_email`), receiving a 6-digit one-time code via SMTP (`SMTP_HOST` / Brevo / Gmail, valid 10 minutes), and verifying it. When enabled, password and Google sign-ins require a 2-step `challenge_token` + email OTP verification before issuing an access token.
- **Optional Recovery Key & Password Toggle (`PasswordInput.jsx`):** Every password and API key input includes an `Eye` / `EyeOff` visibility toggle. Accounts do not auto-generate a recovery key on signup; users can optionally generate or rotate an offline recovery key (`FINCO-XXXX-XXXX-XXXX`) inside **Profile → Password & Sessions** for self-service password resets.

### 3. Home, Navigation & Split-Screen Responsiveness (`App.jsx`, `HomeOverview.jsx`, `AdminDashboard.jsx`)
- **Personalized Home:** Replaces static overview pages with a time-aware greeting (`Good morning` 5–11:59 AM, `Good afternoon` 12–4:59 PM, `Good evening` 5–11:59 PM, `Hello` 12–4:59 AM), quick stats, **Monthly Income vs. Avg Monthly Income** breakdown, and direct actions into Dashboard, Transactions, Goals, and AI Score.
- **Admin Home (`AdminDashboard.jsx`):** Displays platform KPIs (Total Users, Platform Transactions, Pending UPI Reviews, Open Inquiries, Classifier Accuracy), user transaction volume chart, recent statement batches, and a clean User Workspace Summary without personal AI Scores on Admin/Super Admin rows.
- **Sticky Navbar & Split-Screen Slide Bar (`index.css`):** Fixed `Finco` brand header with currency toggle (`$` / `₹`), Groww Light / Sahi Dark theme toggle, notification bell, profile menu, and horizontal scroll slide bar with left/right arrow controls for narrow or split-screen viewports.

### 4. Statement Ingestion, Overlap Protection & Smart ML (`UploadSection.jsx`, `TransactionsPanel.jsx`, `ml_classifier.py`)
- **Multi-Format Upload:** Parses `.csv`, `.xlsx`, `.xls`, `.pdf`, and `.json` statements (`pandas`, `openpyxl`, `pdfplumber`, and `msoffcrypto-tool`), handling single `amount` columns, bank table/line PDFs, and Indian bank split `Debit` / `Credit` (`Withdrawal` / `Deposit`) columns while stripping footer/summary rows and preserving date + time (`tx_date`, `tx_time`) for chronological ordering.
- **Password-Protected Excel & PDF Support (`parsers.py`):** Unprotected Excel and PDF files open directly with no prompt. Encrypted `.xlsx`/`.xls`/`.pdf` statements return `password_required` and display an inline password unlock card in `UploadSection.jsx` without making you re-pick the file.
- **Gap/Overlap Detection & Manual Entry:** Detects date overlap/gaps against existing transactions and prompts **Start Fresh** (saving an automatic snapshot first) or **Merge**. Users can also add single entries manually or reset all transactions with inline confirmation.
- **Dual N-Gram TF-IDF + Logistic Regression Classifier (`v1.1.1`):** Normalizes UPI handles and rail noise tokens (`upi`, `gpay`, `phonepe`, `imps`, `neft`), combines Word `(1, 2)` and Character `char_wb (3, 5)` TF-IDF features (`FeatureUnion`) into `LogisticRegression(C=3.5)`, and routes low-confidence/unknown entries (`< 0.42` or out-of-vocab) into the **Uncategorised** review queue.
- **`Just This One` vs. `Apply to All` Classification Prompt:** Whenever classifying or re-categorising a merchant with multiple entries, Finco checks `/api/transactions/{id}/matching-count` and asks whether to save a `VendorRule` across all matching past/future entries (`Apply to All`) or keep that single purchase separate (`Just This One`, e.g., buying groceries vs. snacks at the same store).

### 5. Analytics, Multi-View Charts, AI Score & Loan Eligibility (`analytics.py`, `Dashboard.jsx`, `ExpenseCharts.jsx`, `AiFinanceScore.jsx`, `LoanAdvisor.jsx`)
- **Income Clarity (`Monthly Income` vs. `Avg Monthly Income`):** Explicitly separates current/override **Monthly Income** (from Profile override or latest statement month) from true multi-month **Avg Monthly Income** across Dashboard, Home, AI Score, and Loan Advisor.
- **Single-Pass 50k+ Aggregator (`Recharts`):** `_single_pass_aggregate` processes 50,000+ transactions in a single tuple pass, powering **Bar**, **Donut**, **Line Trend**, **Stacked Area**, **Radar**, **Categorised Parameters**, and **Classified vs. Unclassified** charts.
- **0–100 AI Score & Loan Capacity:** Scores **Savings Rate (30)**, **Essential vs. Discretionary 50/30/20 Balance (25)**, **Transaction Clarity (15)**, **Spending Consistency (15)**, and **Debt Burden Control (15)**, paired with 12–60 month **Safe Loan Capacity** (`40%` safe EMI / `55%` stretch EMI) and category expense-cut targets.

### 6. Savings Goals, UPI QR Verification & Razorpay (`GoalsPlanner.jsx`, `payments.py`, `AdminConsole.jsx`)
- **Goal Planning & Lock Policies:** Monthly, quarterly, yearly, or custom target-date goals with monthly/weekly/daily pacing, **Piggybank** vs. **Auto-Deduct** scheduling (day `1–28`), and **Emergency Flexible** vs. **Locked Vault** (strictly blocks withdrawals/edits until `100%` collected).
- **UPI QR + Admin Verification & Razorpay:** Generates standard NPCI `upi://pay` QR codes (`qrcode`) and queues submitted UTR IDs (`GoalPaymentRequest`) for Admin approval/rejection without crediting funds upfront. Optional Razorpay REST integration supports one-time Orders, monthly UPI AutoPay Mandates, HMAC-SHA256 signature verification, and idempotent webhooks.

### 7. Ask AI, Help & FAQ, and Role-Separated Notifications
- **Ask AI (`chatbot.py`, `AiChatbot.jsx`):** Builds a live per-user financial corpus (cashflow, categories, top merchants, transactions, AI Score, goals), retrieves top context via TF-IDF cosine similarity, and optionally reasons through an external LLM API key (`GEMINI_API_KEY` or session key) or clean local response mode.
- **Help & FAQ + Support Inbox (`HelpFaqSection.jsx`):** Searchable FAQ cards plus a Support Inquiry form on both the Login screen (guests) and User Help tab (authenticated users), managed in Admin Dashboard.
- **Strict Role-Separated Notifications (`NotificationBell.jsx`):**
  - **Admin / Super Admin Inbox (`target_tab == "admin"`):** Goal UPI payment verification requests (`admin_payment_review`), new support inquiries (`inquiry_new`), and role/category/model audits (`admin_audit`).
  - **User Inbox (`target_tab != "admin"`):** Data added/restored (`statement_upload`), **only that user's** FAQ/inquiry replies (`inquiry_update`), daily due-soon goal payment reminders (`goal_reminder`), successful/approved/auto-deducted goal payments (`goal_payment`), goal completions (`goal_completed`), and profile/2FA/role updates (`profile_update`).
  - Opening the bell dropdown automatically marks all unread notifications in scope as read (`unread_count: 0`). Empty state displays `"No notification received yet."`.

---

## Core Application Workflows

### 1. Authentication, Google Sign-In & 2FA Flow
```mermaid
flowchart TD
    A["User opens Auth Screen"] --> B{"Choose Login Method"}
    B -->|"Email & Password"| C["POST /api/auth/login"]
    B -->|"Continue with Google"| D["Google Identity Services Token"]
    D --> E["POST /api/auth/google (verify tokeninfo)"]
    C --> F{"2FA Enabled?"}
    E --> F
    F -->|"No"| G["Issue JWT Access Token -> Enter Workspace"]
    F -->|"Yes"| H["Issue challenge_token + Email 6-digit OTP"]
    H --> I["POST /api/auth/2fa/login-verify"]
    I --> G
    G --> J{"Account Role"}
    J -->|"user"| K["User Workspace (Home, Dashboard, Transactions, Graphs, Goals, AI Score, Ask AI, Help)"]
    J -->|"admin / super_admin"| L["Admin Workspace (Home, Dashboard, Ask AI)"]
```

### 2. Statement Upload & Vendor Classification Workflow
```mermaid
flowchart TD
    U["Upload CSV / XLSX / JSON"] --> O{"Check Date Overlap or Gap"}
    O -->|"Start Fresh"| S["Auto-Save Snapshot (up to 3 kept) -> Clear & Import"]
    O -->|"Merge"| M["Skip Exact Duplicates & Append"]
    S --> ML["VendorRule Match -> TF-IDF + LogisticRegression"]
    M --> ML
    ML -->|"Confidence >= 0.42 & known vocab"| CAT["Categorised List"]
    ML -->|"Low confidence or noise token"| UNCAT["Uncategorised Review Queue"]
    UNCAT --> POP{"Classify / Re-categorise Modal"}
    POP -->|"Just This One"| ONE["Update Only This Transaction"]
    POP -->|"Apply to All"| ALL["Save VendorRule -> Propagate Matching Rows -> Refresh ML"]
```

### 3. Goal UPI QR Verification & Notification Separation
```mermaid
flowchart LR
    U["User submits UPI QR Transfer + UTR"] -->|"Goal balance unchanged"| PENDING["GoalPaymentRequest (pending)"]
    PENDING -->|"admin_payment_review (target_tab='admin')"| ANOTIF["Admin & Super Admin Notification Bell"]
    ANOTIF --> ADMIN["Admin Reviews in Dashboard"]
    ADMIN -->|"Approve"| CREDIT["Idempotent GoalLedgerEntry Credit + goal_payment User Notification"]
    ADMIN -->|"Reject"| REJ["Balance Unchanged + Rejection User Notification"]
```

---

## Technology Stack

| Layer | Technologies & Libraries |
| :--- | :--- |
| **Frontend UI** | React `18.3.1`, Vite `6.0.5`, Tailwind CSS `3.4.16`, PostCSS `8.4.49`, Autoprefixer `10.4.20`, Lucide React `0.468.0`, Recharts `2.15.0`, `qrcode` `1.5.4` |
| **Backend API** | Python `3.11`, FastAPI `0.115.6`, Uvicorn `0.32.1`, Pydantic `2.10.3`, `python-multipart` `0.0.19`, `httpx` `0.28.1` |
| **Database & Sync** | PostgreSQL (`psycopg2-binary` `2.9.13`), Neon Serverless PostgreSQL (`@neon/config`, Neon CLI/MCP), SQLite fallback (local/test), SQLAlchemy `2.0.36`, `python-dotenv` `1.2.4` |
| **Machine Learning & Data** | `scikit-learn` `1.6.0` (`TfidfVectorizer`, `FeatureUnion`, `LogisticRegression`, `cosine_similarity`), `pandas` `2.2.3`, `numpy` `2.1.3`, `openpyxl` `3.1.5`, `msoffcrypto-tool` `6.1.2`, `pdfplumber` `0.11.11`, `joblib` `1.4.2` |
| **Auth & Security** | `PyJWT` `2.10.1` (`HS256`), PBKDF2-HMAC-SHA256 (`hashlib`), Google Identity Services (`oauth2.googleapis.com/tokeninfo`), SMTP (`smtplib` email OTP) |
| **Testing & Deployment** | `pytest` `8.3.4`, FastAPI `TestClient`, Multi-stage Docker (`node:20-alpine` + `python:3.11-slim`), Render Blueprint (`render.yaml`) |

---

## System Architecture

```mermaid
flowchart LR
    UI["React + Vite SPA\nHome • Dashboard • Transactions • Graphs\nGoals • AI Score • Ask AI • Help • Admin"] -->|"/api (Vite Proxy / Same-Origin)"| API["FastAPI Backend\nJWT + Token Versioning • RBAC\nGoogle Auth • Email OTP 2FA"]
    API --> DB[("PostgreSQL (Neon / Local)\nwith SQLite Fallback")]
    API --> ML["ML & Rules Engine\nWord+Char TF-IDF + LogisticRegression\n+ Per-User VendorRule"]
    API --> AN["Analytics Engine\n50k Single-Pass Aggregator\nAI Score • Loan Capacity • Goal Math"]
    API --> RAG["Ask AI Engine\nTF-IDF Corpus Retrieval"] -->|"Optional Key"| LLM["External LLM API"]
    API --> MAIL["SMTP Mailer (Brevo / Gmail)\n6-Digit 2FA OTP Codes"]
    API --> PAY["Payments Module\nUPI QR • HMAC Verification"] --> RZP["Razorpay API\nOrders • Mandates • Webhooks"]
```

---

## Project Structure

```text
Finance phase 1/
├── README.md
├── Dockerfile                         # Multi-stage build (Node 20 builds frontend -> Python 3.11 FastAPI serves app + SPA)
├── .dockerignore
├── render.yaml                        # Render Blueprint (free Docker web service + health check)
├── neon.ts                            # Neon project branch/config definition
├── start.ps1                          # Local Windows launcher for backend & frontend
├── sample_data/                       # Sample CSV statements for manual testing
├── backend/
│   ├── .env.example                   # Safe template for DATABASE_URL, GOOGLE_CLIENT_ID, SMTP_*
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                    # FastAPI app, lifespan seeding, REST routes, notifications & SPA fallback
│   │   ├── parsers.py                 # Encrypted & plain Excel (.xlsx/.xls) + PDF table/line statement parser
│   │   ├── database.py                # SQLAlchemy ORM models, Postgres/SQLite engine & _ensure_column migrations
│   │   ├── auth.py                    # PBKDF2 hashing, JWT + tv, RBAC (user/admin/super_admin), SMTP OTP, Google verify
│   │   ├── ml_classifier.py           # Word+Char TF-IDF + LogisticRegression pipeline & VendorRule matcher
│   │   ├── analytics.py               # Single-pass aggregator, AI Score, Loan Capacity & Goal breakdowns
│   │   ├── chatbot.py                 # TF-IDF corpus retrieval & optional LLM integration
│   │   ├── payments.py                # NPCI upi://pay QR link builder & Razorpay REST/HMAC helpers
│   │   └── seed.py                    # Default categories + Super Admin, Admin & Demo User seeding
│   ├── data/
│   │   └── transaction_classifier.joblib
│   └── tests/
│       ├── conftest.py                # Isolates pytest in temporary FINAI_DATA_DIR with clean SQLite DB
│       ├── test_50k_performance.py    # 50,000-row upload & query latency benchmark
│       ├── test_account_delete.py     # Two-step 'delete' confirmation & permanent cascade removal
│       ├── test_api.py                # E2E auth, uploads, vendor rule propagation & split Debit/Credit parsing
│       ├── test_chatbot.py            # Retrieval grounding & mocked LLM fallback tests
│       ├── test_classification_scope.py # 'Just This One' vs 'Apply to All' classification propagation
│       ├── test_encrypted_and_pdf_uploads.py # Encrypted & plain Excel (.xlsx) and PDF statement upload tests
│       ├── test_goals.py              # Goal math, auto-deduct, piggybank & lock policy enforcement
│       ├── test_google_auth.py        # Google OAuth config, new/existing user login & 2FA interaction
│       ├── test_ml_and_loan.py        # ML categorisation splits, Indian UPI vendors & loan simulation
│       ├── test_notifications.py      # Role-separated User vs Admin notifications, reminders & read-state APIs
│       ├── test_payments.py           # UPI QR UTR workflow, Admin approval/rejection & Razorpay webhooks
│       ├── test_super_admin.py        # Super Admin make/revoke/delete permissions, session revocation & 403 guards
│       ├── test_support_inquiries.py  # Guest/User Help & FAQ submissions + Admin reply lifecycle
│       └── test_two_factor_auth.py    # Email confirmation, OTP activation, 2-step login, resend & disable
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.js                 # Proxies /api/* -> VITE_API_TARGET
    └── src/
        ├── App.jsx                    # Role-aware tabs, sticky header, slide bar, theme/currency, notifications & modals
        ├── api.js                     # Fetch client supporting VITE_API_BASE or /api proxy
        ├── index.css                  # Tailwind styles, custom scroll slide bar & motion keyframes
        ├── utils/format.js            # Locale-aware currency formatting (en-US / en-IN)
        └── components/
            ├── MotionIntro.jsx        # Pure-code startup motion intro
            ├── AuthView.jsx           # Login/Sign Up/Reset Key, Google Sign-In, 2FA OTP challenge & public FAQ/Support
            ├── HomeOverview.jsx       # User Home with Monthly vs Avg Monthly Income & quick workflow shortcuts
            ├── Dashboard.jsx            # Monthly cashflow summary, Income/Savings cards & financial metrics
            ├── UploadSection.jsx      # Drag/drop CSV/XLSX/JSON import, manual entry, gap/overlap handling & reset
            ├── TransactionsPanel.jsx  # Categorised/Uncategorised tables, search & Just One vs Apply All modal
            ├── ExpenseCharts.jsx      # Bar, Donut, Line, Stacked Area, Radar & Group status charts
            ├── AiFinanceScore.jsx     # 0–100 AI Score gauge, factor breakdown & 50/30/20 reduction targets
            ├── LoanAdvisor.jsx        # Loan capacity & tenure eligibility table
            ├── GoalsPlanner.jsx       # Goal creator, auto-deduct/piggybank, lock vaults, UPI QR & Razorpay
            ├── AiChatbot.jsx          # Ask AI assistant UI & optional LLM key settings
            ├── HelpFaqSection.jsx     # Searchable FAQ accordion & inquiry submission + personal ticket status
            ├── NotificationBell.jsx   # Role-scoped alerts, toast banner & auto mark-read on open
            ├── PasswordInput.jsx      # Shared Eye / EyeOff password reveal input
            ├── ProfileModal.jsx       # Password & Sessions, Email 2FA activation, Backup/Platform Backup & Delete Account
            ├── AdminDashboard.jsx     # Admin/Super Admin Home KPIs, activity chart, uploads & user workspace summary
            └── AdminConsole.jsx       # UPI approvals, Inquiry replies, Categories/ML retrain & Super Admin access control
```

---

## Database Schema

All SQLAlchemy models are defined in [backend/app/database.py](file:///c:/Users/Puskar%20Kumar%20Prasad/Videos/VN/Finance%20phase%201/backend/app/database.py) and auto-initialized/migrated via `init_db()` on startup:

- `users`: `id`, `email`, `full_name`, `password_hash`, `role` (`user` | `admin` | `super_admin`), `monthly_income_override`, `existing_monthly_emi`, `savings_upi_id`, `savings_upi_name`, `token_version`, `recovery_code_hash`, `two_factor_enabled`, `otp_code_hash`, `otp_purpose`, `otp_expires_at`, `is_active`, `created_at`.
- `categories`: `name`, `description`, `keywords`, `is_essential`, `color`.
- `upload_batches` & `transactions`: Uploaded statement rows with `tx_date`, `tx_time`, `tx_type`, `group_status`, `predicted_category`, `category`, `confidence`, `classification_source`, indexed on `(user_id, tx_date, tx_time)` and `(user_id, group_status, tx_date)`.
- `vendor_rules`: Per-user `(user_id, vendor_signature)` overrides learned from `Apply to All` classifications.
- `ml_model_metadata`: Model version, cross-validation accuracy, training sample counts, and confidence threshold history.
- `savings_goals`, `goal_ledger_entries` & `goal_payment_requests`: Goal parameters, schedules, lock policies, ledger history, and UPI UTR verification queue (`pending` / `approved` / `rejected`).
- `chat_messages`: Per-user Ask AI conversation history (`mode`, `model`, `sources_json`).
- `transaction_backup_snapshots`: Up to 3 recent automatic JSON snapshots per user prior to reset/replace uploads.
- `support_inquiries`: Guest and user FAQ/support tickets with `status` (`open` / `in_progress` / `resolved`), `admin_reply`, and reviewer metadata.
- `notifications`: Role-scoped notifications (`user_id`, `kind`, `title`, `message`, `target_tab`, `is_read`, `created_at`).

---

## API Reference

| Group | Endpoints |
| :--- | :--- |
| **Health & Auth** | `GET /api/health`, `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `PATCH /api/auth/profile`, `DELETE /api/auth/account`, `POST /api/auth/change-password`, `POST /api/auth/recovery-code/regenerate`, `POST /api/auth/reset-password`, `POST /api/auth/logout-all` |
| **2FA & Google Auth** | `POST /api/auth/2fa/request-enable`, `POST /api/auth/2fa/verify-enable`, `POST /api/auth/2fa/request-disable`, `POST /api/auth/2fa/verify-disable`, `POST /api/auth/2fa/login-verify`, `POST /api/auth/2fa/login-resend`, `GET /api/auth/google/config`, `POST /api/auth/google` |
| **Categories & Rules** | `GET /api/categories`, `POST /api/categories`, `PUT /api/categories/{id}`, `DELETE /api/categories/{id}`, `GET /api/vendor-rules`, `DELETE /api/vendor-rules/{id}` |
| **Transactions** | `POST /api/transactions/upload`, `POST /api/transactions/upload-sample`, `GET /api/transactions/sample-csv`, `POST /api/transactions/manual`, `GET /api/transactions`, `GET /api/transactions/{id}/matching-count`, `PATCH /api/transactions/{id}/classify`, `POST /api/transactions/bulk-classify`, `DELETE /api/transactions/{id}`, `DELETE /api/transactions/reset/all` |
| **Analytics & Loan** | `GET /api/analytics/dashboard`, `POST /api/analytics/loan-simulate` |
| **Goals & Payments** | `POST /api/goals/preview`, `GET /api/goals`, `POST /api/goals`, `PATCH /api/goals/{id}`, `POST /api/goals/{id}/contribute`, `POST /api/goals/{id}/trigger-auto-deduct`, `POST /api/goals/{id}/withdraw`, `POST /api/goals/{id}/complete`, `DELETE /api/goals/{id}`, `GET /api/payments/config`, `POST /api/goals/{id}/upi-link`, `POST /api/goals/{id}/upi-confirm`, `POST /api/goals/{id}/razorpay/order`, `POST /api/goals/{id}/razorpay/mandate`, `POST /api/goals/{id}/razorpay/verify-payment`, `POST /api/goals/{id}/razorpay/cancel-mandate`, `POST /api/webhooks/razorpay` |
| **Ask AI & Support** | `GET /api/chat/history`, `POST /api/chat/ask`, `DELETE /api/chat/history`, `POST /api/support/inquiries`, `GET /api/support/inquiries/mine` |
| **Notifications** | `GET /api/notifications`, `PATCH /api/notifications/{id}/read`, `POST /api/notifications/read-all`, `DELETE /api/notifications/clear` |
| **Backup & Restore** | `GET /api/backup/snapshots`, `POST /api/backup/snapshots/{id}/restore`, `GET /api/backup/export`, `GET /api/backup/export-csv`, `POST /api/backup/restore` |
| **Admin & Super Admin** | `GET /api/admin/overview`, `GET /api/admin/transactions`, `GET /api/admin/ml/status`, `POST /api/admin/ml/retrain`, `GET /api/admin/goal-payments`, `POST /api/admin/goal-payments/{id}/approve`, `POST /api/admin/goal-payments/{id}/reject`, `GET /api/admin/inquiries`, `PATCH /api/admin/inquiries/{id}`, `POST /api/admin/users` *(Super Admin)*, `PATCH /api/admin/users/{id}/role` *(Super Admin)*, `DELETE /api/admin/users/{id}` *(Super Admin)*, `GET /api/admin/backup/platform-export` *(Super Admin)*, `GET /api/admin/backup/database` *(Super Admin SQLite)* |

---

## Environment Configuration

Configure backend variables in `backend/.env` (see [backend/.env.example](file:///c:/Users/Puskar%20Kumar%20Prasad/Videos/VN/Finance%20phase%201/backend/.env.example)):

| Variable | Purpose | Default / Example |
| :--- | :--- | :--- |
| `DATABASE_URL` | PostgreSQL connection URL (Neon or local Postgres; normalizes `postgres://` → `postgresql://`) | Falls back to SQLite `backend/data/finance_app.db` |
| `FINAI_SECRET_KEY` | JWT signing key (generate a strong random value in production) | Dev fallback in `auth.py` |
| `GOOGLE_CLIENT_ID` | Web Application OAuth Client ID for **Continue with Google** | `""` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | SMTP relay credentials (e.g., Brevo `smtp-relay.brevo.com:587`) for Email OTP 2FA | `""` |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional external LLM key for enhanced **Ask AI** responses | `""` |
| `FINCO_UPI_ID`, `FINCO_UPI_NAME` | Receiver UPI ID & display name for Goal UPI QR | `9046758890@apl` / `Finco Savings` |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | Optional Razorpay test/live keys & webhook HMAC secret | `""` |
| `VITE_API_BASE` *(Frontend build-time)* | Custom API URL when hosting frontend separately from backend | `/api` |

---

## Cloud Deployment (Docker, Render, Cloud Run & Neon)

1. **PostgreSQL Database (Neon):** Link or create a cloud PostgreSQL database (for example via [Neon Console](https://console.neon.tech/) or `neon init`) and copy your pooled `postgresql://...` connection string.
2. **Render Blueprint (`render.yaml`):**
   - Connect your GitHub repository to Render → **New + → Blueprint** (`runtime: docker`, health check `/api/health`, auto-generated `FINAI_SECRET_KEY`).
   - Provide `DATABASE_URL` (your Neon URL), `GOOGLE_CLIENT_ID`, and optional `SMTP_*` variables.
3. **Google Cloud Run / Docker:**
   - Build and run the multi-stage [Dockerfile](file:///c:/Users/Puskar%20Kumar%20Prasad/Videos/VN/Finance%20phase%201/Dockerfile) (Node 20 Alpine builds `frontend/dist`; Python 3.11 Slim serves FastAPI + SPA fallback on `$PORT`, default `8000`; set memory to `1 GiB` on Cloud Run).
4. **Google OAuth Origin:** Add your live `https://...onrender.com` or `https://...run.app` domain under **Authorized JavaScript origins** in Google Cloud Console → **Credentials**.

---

## Running Locally & Testing

### Seeded Accounts
- **Demo User:** `user@finai.local` / `user123`
- **Demo Admin:** `admin@finai.local` / `admin123`
- **Super Admin:** `finco@superadmin.in` / `SuperAdmin123` *(login form only; not shown on demo quick-login cards)*

### 1. Run Backend & Frontend Locally
```powershell
# Backend (FastAPI on http://127.0.0.1:8002)
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8002

# Frontend (Vite on http://127.0.0.1:5175, in a separate terminal)
$env:VITE_API_TARGET = 'http://127.0.0.1:8002'
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5175 --strictPort
```

### 2. Run Backend Tests & Frontend Production Build
```powershell
# Backend test suite (runs isolated via backend/tests/conftest.py)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend production bundle
npm --prefix frontend run build
```
