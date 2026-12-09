# Finco — An AI Finance Health Coach

A full-stack personal finance intelligence platform built with **FastAPI + scikit-learn + SQLite (WAL)** on the backend and **React + Vite + Tailwind CSS + Recharts** on the frontend. Finco automates bank/UPI statement classification, real-time financial health scoring, savings-based loan simulation, goal vaults with **Admin-verified UPI QR** and **Razorpay AutoPay**, and a **TF-IDF + Google Gemini RAG** financial assistant.

---

## Table of Contents

- [Key Features & How They Work](#key-features--how-they-work)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Project Structure](#project-structure)
- [Database Schema](#database-schema)
- [API Reference](#api-reference)
- [Environment Configuration](#environment-configuration)
- [Running Locally & Testing](#running-locally--testing)

---

## Key Features & How They Work

### 1. Theme-Aware Startup Motion Intro (`MotionIntro.jsx`)
- **100% Pure Code Animation**: Built using React `requestAnimationFrame`, high-DPI HTML5 `<canvas>` perspective starfield/grid projection, SVG brand emblem (`FincoBrandMark`), and CSS `@keyframes` (`fin-curtain-text`, `fin-fade-up`) with zero external video or animation libraries.
- **4-Act Feature Walkthrough (~10.6s)**:
  - **Act 1 (`01/04` — Spending Tracker)**: Animates real category spending bars (`Rent & Housing`, `Food & Groceries`, `Bills & Utilities`, `Fast Food & Orders`).
  - **Act 2 (`02/04` — Saving & Analysis)**: Animates live Income vs. Spending vs. Monthly Savings counters alongside an **AI Health Score** card and actionable saving tip.
  - **Act 3 (`03/04` — Goals & Loan Safety)**: Highlights monthly/yearly goal tracking, Vault Lock vs. Emergency access, safe EMI checks, and the Gemini AI Coach.
  - **Act 4 (`04/04` — Brand Lockup)**: Reveals **Finco — An AI Finance Health Coach** before dissolving into the app.
- **Inverted Contrast Modes & Controls**: Automatically flips contrast relative to the active UI theme (`dark` app theme displays the Porcelain Ivory & Royal Cobalt studio intro; `light` app theme displays the Cosmic Plum & Sovereign Gold intro), supports `Skip Intro →` / `Esc`, respects `prefers-reduced-motion: reduce`, and can be replayed anytime via the navbar **Play** button.

### 2. Statement Ingestion, Chronological Sorting & Self-Learning ML (`ml_classifier.py`)
- **Flexible Statement Parsing (`main.py`)**: Accepts `.csv`, `.xlsx`, `.xls`, and `.json` uploads via `pandas`/`openpyxl`, supporting single `amount` columns as well as Indian bank split `Debit`/`Credit` (`Withdrawal`/`Deposit`) columns while automatically filtering footer/summary rows (`Total`, `Closing Balance`, etc.). Preserves both transaction date (`tx_date`) and time (`tx_time`) for chronological sorting (`asc`/`desc`).
- **Dual N-Gram TF-IDF + Logistic Regression Classifier (`v1.1.1`)**:
  - Normalizes descriptions/merchants by stripping UPI handles (`@okicici`, `@ybl`, etc.), numeric reference IDs, and generic rail tokens (`upi`, `gpay`, `phonepe`, `imps`, `neft`).
  - Extracts combined features via `FeatureUnion` (**Word TF-IDF** `(1, 2)` + **Character `char_wb` TF-IDF** `(3, 5)`) fed into a class-balanced `LogisticRegression(C=3.5)` classifier.
  - Uses confidence gating (`confidence_threshold = 0.42`), out-of-distribution vocabulary checks (`known_vocab`), and `UNKNOWN_NOISE_PATTERNS` to split transactions into **Categorised** (`Food`, `Fast Food`, `Travel`, `Hotel`, `Bills`, `People`, `Rent`, `Shopping`, `Healthcare`, `Entertainment`, `Income`) and **Uncategorised** review queues.
- **Automatic Vendor Rule Propagation**: When a user classifies an uncategorised vendor (e.g., `Ganesh Pan Bhandar` → `Food`), Finco extracts normalized signatures (`VendorRule`), updates all matching existing transactions for that user, incrementally refreshes the ML model (`_quick_refresh_ml_from_feedback`), and auto-applies the rule to future uploads.

### 3. Single-Pass Analytics & Customizable Expense Graphs (`analytics.py`, `ExpenseCharts.jsx`)
- **High-Speed Aggregation**: `_single_pass_aggregate` processes **50,000+ transactions** in a single pass over lightweight SQLAlchemy tuple projections (~0.25s–0.55s in benchmarks).
- **Multi-View Visualizations (`Recharts`)**: Interactive **Bar**, **Donut / Pie**, **Line Trend**, **Stacked Area**, **Category Radar**, **Group 1 Categorised Parameters (100% Share Breakdown)**, and **Group 2 Uncategorised Progress (Pending vs. Classified)** charts.

### 4. Real-Time AI Finance Health Score (`analytics.py`, `AiFinanceScore.jsx`)
Computes a **0–100 Health Score** (mapped to Grade `A+`–`D` and a **300–900 credit-scale equivalent**) across 5 weighted components:
- **Savings Rate** (`30 pts`)
- **Essential vs. Discretionary Balance** (`25 pts`)
- **Transaction Clarity** (`15 pts`)
- **Spending Consistency** (`15 pts`)
- **Debt Burden Control** (`15 pts`)

Also surfaces top monthly expenditure drivers, 50/30/20 reduction targets (`reduction_targets`), concrete saving tips (`how_to_save_tips`), and the **Projected Score** achievable by following the recommendations.

### 5. Savings-Based Loan Eligibility & Desired Savings Simulator (`analytics.py`, `LoanAdvisor.jsx`)
- Computes **Net Free Monthly Savings** (`monthly_savings - existing_monthly_emi`), **Safe Monthly EMI** (`40%` of net free savings), and **Max Stretch EMI** (`55%`), converting EMIs into exact borrowing capacity across `12–60` month tenures using standard reducing-balance amortization (`_principal_from_emi` / `_emi_from_principal`).
- **Save During Loan Goal (`desired_savings_while_loan`)**: Evaluates whether a requested loan leaves the user's desired monthly savings buffer intact (`Safe & Affordable`, `Meets Your Savings Goal`, `Short of Your Savings Goal`, or `Too Risky`).
- **Tailored Expense-Cut Repayment Plan**: When current savings fall short of `(Required EMI + Desired Monthly Savings)`, `_plan_category_expense_cuts` prioritizes non-essential categories (`Shopping`, `Fast Food`, `Entertainment`, `Hotel`, `People`, etc.) in `5%` increments starting at `10%` to produce an exact monthly budget cap plan.

### 6. Goals Vaults, Real UPI QR & Admin Payment Verification (`GoalsPlanner.jsx`, `payments.py`, `AdminConsole.jsx`)
- **Flexible Goal Planning**: Create **Monthly** (`1m`), **Quarterly** (`3m`), **Yearly** (`12m`), or **Custom** goals with live monthly/weekly/daily pacing, milestone projections, and category-cut plans (`compute_goal_breakdown`).
- **Funding & Withdrawal Policies**:
  - **Auto-Deduct vs. Piggybank**: Schedule authorized monthly deductions (`day 1–28` via `next_deduction_date` evaluated automatically on load or manually triggered) or fund manually like a piggybank.
  - **Emergency Flexible vs. Locked Vault**: `emergency_flexible` lets the user withdraw partial or full balance (`Take All`) anytime; `locked` blocks all withdrawals and policy changes with HTTP `403` until `100%` of the target amount is collected.
- **QR-Gated Add Funds + Admin UTR Verification**:
  - Clicking **Add Funds (QR Pay)** (or quick amount chips / **Complete** with remaining balance) generates a standard NPCI `upi://pay` deep link and scannable QR code (`qrcode`) addressed to the server-configured receiver (`9046758890@apl` / `Finco Savings`) **without adding money upfront**.
  - Submitting a UTR / Ref ID creates a `GoalPaymentRequest` with `status = "pending"` while keeping the goal balance unchanged (`₹0` or prior approved amount).
  - Admins verify received payments inside **Admin Console → Goal UPI Payment Verifications** (`Approve & Credit` credits the goal ledger idempotently; `Reject` leaves the balance untouched).
- **Razorpay Checkout & UPI AutoPay Mandates (`payments.py`)**: Optional server-side Razorpay integration supporting one-time Orders (`/razorpay/order`), monthly UPI AutoPay Subscriptions (`/razorpay/mandate`), constant-time HMAC-SHA256 verification (`/razorpay/verify-payment`), mandate cancellation, and idempotent webhooks (`/api/webhooks/razorpay`).

### 7. Hybrid AI Chatbot: TF-IDF RAG + Google Gemini (`chatbot.py`, `AiChatbot.jsx`)
1. **TF-IDF Context Retrieval**: Builds a live per-user document corpus (`overview`, `category-ranking` across 100% of spending categories, per-category docs, top 50 debit merchants, query-matched transactions, `ai-score` tips/targets, `loan-advisor`, `savings_goal` summaries, and financial knowledge docs). Ranks documents via `TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)` + `cosine_similarity` while pinning core account grounding docs (`overview`, `category-ranking`, `ai-score`).
2. **Google Gemini LLM Reasoning**: Sends the TF-IDF retrieved context and conversation history (`ChatMessage`) to Google Gemini's REST API (`gemini-3.5-flash-lite` default, plus `gemini-3.5-flash` / `gemini-2.5-pro`) using `x-goog-api-key` (either a user-supplied session key or server `GEMINI_API_KEY`). Automatically retries deprecated/404 model selections with `gemini-3.5-flash-lite`.
3. **Graceful Local Fallback**: If no Gemini key is configured or the API is unreachable, `_build_tfidf_fallback_reply` responds cleanly using the TF-IDF retrieved records.

### 8. Role-Based Admin Console (`AdminConsole.jsx`)
- **System KPIs**: Total users, system transactions, global categorised/uncategorised counts, and average user AI score.
- **Goal UPI Payment Verifications**: Filterable (`Pending`, `Approved`, `Rejected`, `All`) queue with optional verification notes.
- **Category & ML Management**: Create/edit/delete categories and keywords, toggle user roles/active state, adjust ML confidence threshold, and trigger 1-click model retraining on user feedback.

---

## Technology Stack

| Layer | Technologies & Versions |
| :--- | :--- |
| **Backend API** | Python `3.11.9`, FastAPI `0.115.6`, Uvicorn `0.32.1`, Pydantic `2.10.3`, httpx `0.28.1` |
| **Database & Auth** | SQLAlchemy `2.0.36`, SQLite (WAL mode + `PRAGMA table_info` auto-migrations), PyJWT `2.10.1` (`HS256`, 7-day expiry), PBKDF2-HMAC-SHA256 password hashing |
| **ML & Data Processing** | scikit-learn `1.6.0` (`TfidfVectorizer`, `FeatureUnion`, `LogisticRegression`, `cosine_similarity`), pandas `2.2.3`, numpy `2.1.3`, openpyxl `3.1.5`, joblib `1.4.2` |
| **Frontend UI** | React `18.3.1`, Vite `6.0.5`, Tailwind CSS `3.4.16`, Recharts `2.15.0`, lucide-react `0.468.0`, qrcode (`npm`) |
| **Payments & LLM** | NPCI `upi://pay` QR + Razorpay REST API (`HMAC-SHA256`), Google Gemini REST API (`generateContent`) |
| **Testing** | pytest `8.3.4`, FastAPI `TestClient`, isolated `FINAI_DATA_DIR` temp DB fixture (`conftest.py`) |

---

## System Architecture

```mermaid
flowchart LR
    UI["React + Vite Frontend (:5173)\nMotionIntro • Dashboard • Goals • AI Chat • Admin"] -->|/api proxy| API["FastAPI Backend (:8000)\nJWT Auth + RBAC"]
    API --> DB[("SQLite (WAL)\nfinance_app.db")]
    API --> ML["ML Classifier\nTF-IDF + LogisticRegression\n+ VendorRule Matching"]
    API --> AN["Analytics Engine\nSingle-Pass Aggregator\nAI Score • Loan • Goal Plans"]
    API --> RAG["Chatbot RAG\nTF-IDF Cosine Retrieval"] -->|x-goog-api-key| GEM["Google Gemini API\ngemini-3.5-flash-lite"]
    API --> PAY["Payments Module\nUPI QR • HMAC Verification"] --> RZP["Razorpay API\nOrders • Subscriptions • Webhooks"]
```

---

## Project Structure

```text
finance_project/
├── README.md
├── start.ps1                          # Launches FastAPI (:8000) and Vite (:5173) together
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                    # FastAPI app, lifespan seeding, all REST & webhook routes
│   │   ├── database.py                # SQLAlchemy ORM models, WAL pragmas, schema migrations
│   │   ├── auth.py                    # PBKDF2 password hashing & JWT bearer auth (168h TTL)
│   │   ├── ml_classifier.py           # Word+Char TF-IDF + LogisticRegression + VendorRule engine
│   │   ├── analytics.py               # Single-pass aggregation, AI Score, Loan & Goal calculators
│   │   ├── chatbot.py                 # TF-IDF RAG corpus builder, Gemini caller & fallback engine
│   │   ├── payments.py                # UPI deep-link builder & Razorpay REST / HMAC helpers
│   │   └── seed.py                    # Default categories, keywords, demo Admin & User seeding
│   ├── data/                          # SQLite DB & trained joblib model (ignored/isolated in tests)
│   ├── sample_data/                   # Sample CSV transaction statements for testing
│   └── tests/
│       ├── conftest.py                # Isolates pytest in temporary FINAI_DATA_DIR
│       ├── test_api.py                # End-to-end auth, upload, vendor propagation, split debit/credit
│       ├── test_ml_and_loan.py        # ML splits, Indian UPI classification, loan & savings goal math
│       ├── test_goals.py              # Goal breakdowns, auto-deduct consent, locks, complete & delete
│       ├── test_chatbot.py            # TF-IDF grounding, fallback & mocked Gemini retry tests
│       ├── test_payments.py           # UPI QR, Admin approval/rejection, Razorpay orders/webhooks
│       └── test_50k_performance.py    # 50,000-row upload, pagination & analytics latency benchmark
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.js                 # Proxies /api/* -> http://127.0.0.1:8000
    └── src/
        ├── App.jsx                    # Navigation, currency ($/₹), theme toggle, session restore
        ├── api.js                     # Typed fetch wrapper for all backend routes
        ├── index.css                  # Tailwind styles & pure-code motion keyframes
        ├── utils/format.js            # Locale-aware currency formatting (en-US / en-IN)
        └── components/
            ├── MotionIntro.jsx        # 10.6s 4-Act code-only opening motion (theme-inverted)
            ├── AuthView.jsx           # Login / Register & 1-click demo login cards
            ├── UploadSection.jsx      # Statement upload & sample dataset trigger
            ├── TransactionsPanel.jsx  # Categorised/Uncategorised lists, search, manual/bulk edit
            ├── ExpenseCharts.jsx      # Multi-type spend, trend, radar & parameter share charts
            ├── AiFinanceScore.jsx     # 0–100 score card, drivers, 50/30/20 reduction targets
            ├── LoanAdvisor.jsx        # Loan capacity, Save During Loan & expense-cut repayment plan
            ├── GoalsPlanner.jsx       # Goal builder, auto-deduct/piggybank, locks, UPI QR & Razorpay
            ├── AiChatbot.jsx          # TF-IDF context inspector, Gemini settings & markdown chat
            └── AdminConsole.jsx       # KPIs, UPI payment approvals, users, categories, ML retrain
```

---

## Database Schema

All tables are defined in [database.py](file:///C:/Users/Puskar%20Kumar%20Prasad/Videos/VN/finance_project/backend/app/database.py) and initialized automatically on startup via `init_db()`:

- `users`: Auth credentials, role (`admin`/`user`), `monthly_income_override`, `existing_monthly_emi`, `savings_upi_id`, `savings_upi_name`.
- `categories`: Name, description, comma-separated keywords, `is_essential` flag, and chart color.
- `upload_batches` & `transactions`: Uploaded statements with `tx_date`, `tx_time`, `tx_type`, `group_status`, `predicted_category`, `category`, `confidence`, `classification_source`, and composite `(user_id, tx_date, tx_time)` / `(user_id, group_status, tx_date)` indexes.
- `vendor_rules`: Per-user `(user_id, vendor_signature)` mappings learned from manual classifications.
- `ml_model_metadata`: Model version, CV accuracy, training sample counts, and confidence threshold history.
- `savings_goals`, `goal_ledger_entries` & `goal_payment_requests`: Goal definitions, funding schedules, lock policies, ledger audit trail, and pending/approved/rejected UPI UTR verification requests.
- `chat_messages`: Persistent per-user conversation turns with `mode`, `model`, and `sources_json`.

---

## API Reference

| Group | Endpoints |
| :--- | :--- |
| **Health & Auth** | `GET /api/health`, `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `PATCH /api/auth/profile` |
| **Categories** | `GET /api/categories`, `POST /api/categories`, `PUT /api/categories/{id}`, `DELETE /api/categories/{id}` |
| **Transactions** | `POST /api/transactions/upload`, `POST /api/transactions/upload-sample`, `POST /api/transactions/manual`, `GET /api/transactions`, `PATCH /api/transactions/{id}/classify`, `POST /api/transactions/bulk-classify`, `DELETE /api/transactions/{id}`, `DELETE /api/transactions/reset/all` |
| **Analytics & Loan** | `GET /api/analytics/dashboard`, `POST /api/analytics/loan-simulate` |
| **Goals & Payments** | `POST /api/goals/preview`, `GET /api/goals`, `POST /api/goals`, `PATCH /api/goals/{id}`, `POST /api/goals/{id}/contribute`, `POST /api/goals/{id}/trigger-auto-deduct`, `POST /api/goals/{id}/withdraw`, `POST /api/goals/{id}/complete`, `DELETE /api/goals/{id}`, `GET /api/payments/config`, `POST /api/goals/{id}/upi-link`, `POST /api/goals/{id}/upi-confirm`, `POST /api/goals/{id}/razorpay/order`, `POST /api/goals/{id}/razorpay/mandate`, `POST /api/goals/{id}/razorpay/verify-payment`, `POST /api/goals/{id}/razorpay/cancel-mandate`, `POST /api/webhooks/razorpay` |
| **AI Chatbot** | `GET /api/chat/history`, `POST /api/chat/ask`, `DELETE /api/chat/history` |
| **Admin Console** | `GET /api/admin/overview`, `GET /api/admin/transactions`, `PATCH /api/admin/users/{id}/role`, `GET /api/admin/ml/status`, `POST /api/admin/ml/retrain`, `GET /api/admin/goal-payments`, `POST /api/admin/goal-payments/{id}/approve`, `POST /api/admin/goal-payments/{id}/reject` |

---

## Environment Configuration

Optional environment variables on the backend server:

| Variable | Purpose | Default |
| :--- | :--- | :--- |
| `FINAI_SECRET_KEY` | JWT signing secret | Dev fallback key in `auth.py` |
| `FINAI_DATA_DIR` | SQLite & ML model directory | `backend/data` |
| `GEMINI_API_KEY` | Google Gemini API key for AI Chatbot | `""` (falls back to TF-IDF mode or session key) |
| `GEMINI_MODEL` | Default Gemini model | `gemini-3.5-flash-lite` |
| `FINCO_UPI_ID` | Receiver UPI ID for Goal QR Pay | `9046758890@apl` |
| `FINCO_UPI_NAME` | Receiver Payee Name on UPI QR | `Finco Savings` |
| `RAZORPAY_KEY_ID` | Razorpay Test/Live Key ID | `""` |
| `RAZORPAY_KEY_SECRET` | Razorpay Key Secret | `""` |
| `RAZORPAY_WEBHOOK_SECRET` | Razorpay Webhook HMAC Secret | Falls back to `RAZORPAY_KEY_SECRET` |

---

## Running Locally & Testing

### Demo Accounts (Seeded Automatically)
- **Standard User**: `user@finai.local` / `user123`
- **System Admin**: `admin@finai.local` / `admin123`

### 1. Start Both Servers (`start.ps1`)
```powershell
.\start.ps1
```
Or start them individually:

```powershell
# Backend (FastAPI on http://127.0.0.1:8000)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend (Vite on http://127.0.0.1:5173)
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

### 2. Run Backend Tests & Frontend Production Build
```powershell
# Backend test suite (runs against an isolated temp directory via conftest.py)
cd backend
.\.venv\Scripts\python.exe -m pytest -v -s

# Frontend production bundle
cd frontend
npm run build
```
