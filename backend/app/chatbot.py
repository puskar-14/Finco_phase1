import os
import re
from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .analytics import build_analytics_dashboard, compute_goal_breakdown
from .database import Category, SavingsGoal, User

DEFAULT_GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
ALLOWED_GEMINI_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-pro",
)
MODEL_NAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,64}$")

FINANCIAL_KNOWLEDGE_DOCS = [
    {
        "source_type": "knowledge_base",
        "title": "50/30/20 Budgeting & Discretionary Cut Strategy",
        "content": (
            "The 50/30/20 rule allocates 50% of net income to essential needs (Rent, Food, Bills, Healthcare), "
            "30% to discretionary lifestyle spend (Shopping, Fast Food, Hotel, Entertainment), and at least 20% to savings "
            "and debt repayment. Trimming top discretionary categories by 10% to 30% frees cashflow fastest without disrupting essentials."
        ),
    },
    {
        "source_type": "knowledge_base",
        "title": "Loan EMI Affordability & Safe Borrowing Rules",
        "content": (
            "Total monthly EMIs should stay below 40% to 55% of net free monthly savings so an emergency cushion remains intact. "
            "Desired Savings While Loan keeps a dedicated monthly savings reserve alongside the loan EMI. Extending tenure reduces "
            "monthly EMI pressure but increases total interest paid."
        ),
    },
    {
        "source_type": "knowledge_base",
        "title": "FinAI Savings Goals: Auto-Deduct, Piggybank & Locked Vaults",
        "content": (
            "FinAI supports Monthly, Quarterly, Yearly, and Custom goals. Auto-Deduct schedules an authorized recurring monthly deduction "
            "on day 1-28 of every month. Piggybank mode accepts manual top-ups anytime. Emergency Flexible allows partial or full "
            "withdrawal anytime in emergencies, while Locked Vault strictly blocks withdrawals until 100% of the target amount is collected."
        ),
    },
    {
        "source_type": "knowledge_base",
        "title": "How Finco Smart Classification & Vendor Learning Works",
        "content": (
            "Finco uses smart pattern recognition and adaptive learning to auto-classify bank and UPI transactions. "
            "When a user classifies an uncategorised vendor such as a local store or food stall, Finco creates a VendorRule that "
            "immediately propagates to related existing transactions and future uploads."
        ),
    },
]


def get_gemini_api_key(override_key: Optional[str] = None) -> str:
    if override_key and override_key.strip():
        return override_key.strip()
    return (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or ""
    ).strip()


def _sanitize_model_name(model_name: Optional[str]) -> str:
    candidate = (model_name or DEFAULT_GEMINI_MODEL).strip()
    if MODEL_NAME_RE.match(candidate):
        return candidate
    return DEFAULT_GEMINI_MODEL


def build_user_rag_corpus(
    transactions: List[Any],
    categories: List[Category],
    user: User,
    goals: List[SavingsGoal],
    query: str = "",
    currency: str = "$",
) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    """Construct TF-IDF searchable financial documents grounded in the user's live data."""
    dash = build_analytics_dashboard(transactions, categories, user, currency=currency)
    sav = dash["savings_summary"]
    score = dash["ai_finance_score"]
    loan = dash["loan_recommendation"]
    counts = dash["counts"]

    docs: List[Dict[str, str]] = []

    # 1. Core Financial Snapshot
    docs.append(
        {
            "id": "overview",
            "source_type": "cashflow_summary",
            "title": "Monthly Income, Expenses & Savings Overview",
            "content": (
                f"User {user.full_name} has {counts['total']} total transactions "
                f"({counts['categorised']} categorised, {counts['uncategorised']} uncategorised) across {sav['months_count']} month(s). "
                f"Average monthly income: {currency}{sav['monthly_income']:,.2f}. "
                f"Average monthly expenses: {currency}{sav['monthly_expense']:,.2f}. "
                f"Net monthly savings: {currency}{sav['monthly_savings']:,.2f} ({sav['savings_rate']}% savings rate). "
                f"Existing monthly EMI: {currency}{float(user.existing_monthly_emi or 0.0):,.2f}. "
                f"Net free savings after EMI: {currency}{loan['net_free_savings']:,.2f}/month."
            ),
        }
    )

    # 2. Complete Category Spending Ranking Doc (highest to lowest) + per-category docs
    total_exp_for_pct = max(1.0, float(sav.get("total_expense") or 0.0))
    cat_rank_parts = []
    for cat in dash["category_breakdown"]:
        monthly_cat = round(cat["amount"] / max(1, sav["months_count"]), 2)
        cat_pct = round((cat["amount"] / total_exp_for_pct) * 100.0, 1)
        kind = "Essential" if cat["is_essential"] else "Discretionary"
        cat_rank_parts.append(
            f"{cat['category']} ({kind}): {currency}{monthly_cat:,.2f}/mo ({cat_pct}%, total {currency}{cat['amount']:,.2f}, {cat['count']} txns)"
        )
        docs.append(
            {
                "id": f"category-{cat['category']}",
                "source_type": "category_spend",
                "title": f"{cat['category']} Spending ({kind})",
                "content": (
                    f"Category {cat['category']} ({kind}): total spent {currency}{cat['amount']:,.2f} "
                    f"({currency}{monthly_cat:,.2f}/month average), representing {cat_pct}% of expenses "
                    f"across {cat['count']} transaction(s)."
                ),
            }
        )

    if cat_rank_parts:
        docs.append(
            {
                "id": "category-ranking",
                "source_type": "category_ranking",
                "title": "Complete Spending Breakdown Ranked Highest to Lowest (Cut & Deduct Targets)",
                "content": (
                    "All expense categories ranked highest to lowest: "
                    + " | ".join(cat_rank_parts)
                    + f". Monthly essential spend: {currency}{score['monthly_expenditure_summary']['essential_monthly']:,.2f} "
                    f"({score['monthly_expenditure_summary']['essential_pct']}%), "
                    f"discretionary spend: {currency}{score['monthly_expenditure_summary']['discretionary_monthly']:,.2f} "
                    f"({score['monthly_expenditure_summary']['discretionary_pct']}%), "
                    f"uncategorised spend: {currency}{score['monthly_expenditure_summary']['uncategorised_monthly']:,.2f} "
                    f"({score['monthly_expenditure_summary']['uncategorised_pct']}%)."
                ),
            }
        )

    # 3. Single-pass merchant aggregation & query-matched transactions
    q_tokens = {
        tok
        for tok in re.findall(r"[a-zA-Z0-9]{2,}", (query or "").lower())
        if tok not in {"how", "much", "did", "what", "are", "the", "for", "and", "with", "spend", "spent", "can", "save"}
    }
    merchant_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"amount": 0.0, "count": 0, "cats": set(), "last_date": ""}
    )
    matched_tx_rows: List[Tuple[int, str, float, str, str, str]] = []

    for row in transactions:
        # Handle both full ORM Transaction and tuple rows
        if isinstance(row, tuple) or hasattr(row, "_fields"):
            tx_date, amount, tx_type, _grp, category = row[0], float(row[1]), row[2], row[3], row[4]
            desc = row[6] if len(row) > 6 else ""
            merch = row[7] if len(row) > 7 else ""
            tx_time = row[8] if len(row) > 8 else ""
        else:
            tx_date = row.tx_date
            amount = float(row.amount)
            tx_type = row.tx_type
            category = row.category
            desc = row.description or ""
            merch = row.merchant or ""
            tx_time = getattr(row, "tx_time", "") or ""

        label = (merch or desc or "Unknown").strip()
        if tx_type == "debit" and label:
            st = merchant_stats[label]
            st["amount"] += amount
            st["count"] += 1
            if category:
                st["cats"].add(category)
            dt_str = f"{tx_date} {tx_time}".strip()
            if dt_str > st["last_date"]:
                st["last_date"] = dt_str

        if q_tokens:
            hay = f"{desc} {merch} {category or ''}".lower()
            hits = sum(1 for tok in q_tokens if tok in hay)
            if hits > 0:
                matched_tx_rows.append(
                    (hits, f"{tx_date} {tx_time}".strip(), amount, tx_type, category or "Uncategorised", desc or merch)
                )

    top_merchants = sorted(
        merchant_stats.items(), key=lambda kv: kv[1]["amount"], reverse=True
    )[:50]
    for idx, (m_name, st) in enumerate(top_merchants):
        cats_str = ", ".join(sorted(st["cats"])) if st["cats"] else "Uncategorised"
        docs.append(
            {
                "id": f"merchant-{idx}",
                "source_type": "merchant_summary",
                "title": f"Merchant: {m_name}",
                "content": (
                    f"Merchant or vendor '{m_name}' ({cats_str}): {st['count']} debit transaction(s), "
                    f"total spent {currency}{st['amount']:,.2f}, average {currency}{st['amount']/max(1, st['count']):,.2f} per transaction, "
                    f"most recent activity {st['last_date']}."
                ),
            }
        )

    matched_tx_rows.sort(key=lambda r: (r[0], r[2]), reverse=True)
    for idx, (_hits, dt_str, amt, ttype, cat_name, desc_txt) in enumerate(matched_tx_rows[:20]):
        docs.append(
            {
                "id": f"tx-{idx}",
                "source_type": "transaction_match",
                "title": f"Transaction on {dt_str}: {desc_txt[:60]}",
                "content": (
                    f"Transaction '{desc_txt}' ({ttype}) on {dt_str} for {currency}{amt:,.2f}, category: {cat_name}."
                ),
            }
        )

    # 4. AI Finance Score & Real-Time Expenditure Tips Doc
    tips_txt = " | ".join(
        (t if isinstance(t, str) else f"{t.get('title', '')}: {t.get('detail', '')}")
        for t in (score.get("how_to_save_tips") or [])
    )
    reductions_txt = ", ".join(
        f"cut {r['category']} by {r['recommended_cut_pct']}% (+{currency}{r['monthly_savings']:,.2f}/mo)"
        for r in (score.get("reduction_targets") or [])
    )
    drivers_txt = ", ".join(
        f"{d['category']} ({currency}{d['monthly_amount']:,.2f}/mo, {d['share_pct']}%)"
        for d in (score.get("top_spending_drivers") or [])
    )
    docs.append(
        {
            "id": "ai-score",
            "source_type": "ai_finance_score",
            "title": f"AI Finance Score {score['score']}/100 (Grade {score['grade']})",
            "content": (
                f"AI Finance Score is {score['score']}/100 ({score['rating_label']}, Grade {score['grade']}). "
                f"Projected score with savings tips: {score.get('projected_score', score['score'])}/100. "
                f"Top spending drivers: {drivers_txt or 'None yet'}. "
                + (f"Reduction targets: {reductions_txt}. " if reductions_txt else "")
                + f"Real-time savings recommendations: {tips_txt or 'Upload statements for personalized saving tips.'}"
            ),
        }
    )

    # 5. Loan Eligibility Doc
    docs.append(
        {
            "id": "loan-advisor",
            "source_type": "loan_advisor",
            "title": f"Loan Eligibility: {loan['eligibility_status']}",
            "content": (
                f"Loan eligibility status: {loan['eligibility_status']}. {loan['reason']} "
                f"Recommended 36-month safe loan amount: {currency}{loan['recommended_loan_amount']:,.2f} "
                f"(safe EMI {currency}{loan['safe_monthly_emi']:,.2f}/mo). "
                f"Max stretch loan: {currency}{loan['max_loan_amount']:,.2f} "
                f"(max EMI {currency}{loan['max_monthly_emi']:,.2f}/mo). "
                f"{loan.get('boost_tip') or ''}"
            ).strip(),
        }
    )

    # 6. Savings Goals Docs
    for g in goals:
        bd = compute_goal_breakdown(
            user=user,
            savings_summary=sav,
            category_breakdown=dash["category_breakdown"],
            target_amount=g.target_amount,
            current_amount=g.current_amount,
            period_type=g.period_type,
            duration_months=g.duration_months,
            target_date=g.target_date,
            funding_mode=g.funding_mode,
            deduction_day=g.deduction_day,
            auto_deduct_amount=g.auto_deduct_amount,
            lock_policy=g.lock_policy,
            currency=currency,
        )
        cuts = ", ".join(
            f"limit {c['category']} by {c['limit_pct']}% (+{currency}{c['monthly_saved']:,.2f}/mo)"
            for c in bd["expense_limits"]
        )
        docs.append(
            {
                "id": f"goal-{g.id}",
                "source_type": "savings_goal",
                "title": f"Goal: {g.title} ({g.period_type})",
                "content": (
                    f"Savings goal '{g.title}' ({g.period_type}, {g.duration_months} months, status: {g.status}): "
                    f"collected {currency}{g.current_amount:,.2f} of {currency}{g.target_amount:,.2f} ({bd['progress_pct']}%). "
                    f"Planned monthly savings: {currency}{bd['planned_monthly_contribution']:,.2f}/mo. "
                    f"Mode: {g.funding_mode}"
                    + (f" on day {g.deduction_day}/month" if g.funding_mode == "auto_deduct" else "")
                    + f". Lock policy: {g.lock_policy}. Budget fit: {bd['affordability_status']}. "
                    + (f"Recommended cuts: {cuts}." if cuts else bd["summary"])
                ),
            }
        )

    # 7. Financial Knowledge Base Docs
    for idx, kb in enumerate(FINANCIAL_KNOWLEDGE_DOCS):
        docs.append(
            {
                "id": f"kb-{idx}",
                "source_type": kb["source_type"],
                "title": kb["title"],
                "content": kb["content"],
            }
        )

    return docs, dash


def retrieve_tfidf_context(
    query: str,
    docs: List[Dict[str, str]],
    top_k: int = 6,
) -> List[Dict[str, Any]]:
    """Rank financial documents against the user query using TF-IDF cosine similarity."""
    if not docs:
        return []

    corpus = [f"{d['title']} {d['content']}" for d in docs]
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        stop_words="english",
        sublinear_tf=True,
    )
    try:
        tfidf_matrix = vectorizer.fit_transform(corpus)
        query_vec = vectorizer.transform([query])
        sims = cosine_similarity(query_vec, tfidf_matrix).flatten()
    except ValueError:
        sims = [0.0] * len(docs)

    q_lower = (query or "").lower()
    q_words = [w for w in re.findall(r"[a-zA-Z0-9]{2,}", q_lower)]

    scored = []
    for idx, doc in enumerate(docs):
        base_score = float(sims[idx])
        title_lower = doc["title"].lower()
        exact_boost = 0.0
        for w in q_words:
            if w in title_lower:
                exact_boost += 0.12
        final_score = min(1.0, round(base_score + exact_boost, 4))
        scored.append((final_score, base_score, idx, doc))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    selected = scored[: max(1, top_k)]

    # Always ensure core account grounding docs are included alongside TF-IDF matches
    pinned_ids = ("overview", "category-ranking", "ai-score")
    selected_ids = {item[3]["id"] for item in selected}
    for pid in pinned_ids:
        if pid not in selected_ids:
            pinned_item = next((item for item in scored if item[3]["id"] == pid), None)
            if pinned_item is not None:
                selected.append(pinned_item)
                selected_ids.add(pid)

    return [
        {
            "id": item[3]["id"],
            "source_type": item[3]["source_type"],
            "title": item[3]["title"],
            "content": item[3]["content"],
            "score": item[0],
        }
        for item in selected
    ]


def _post_gemini_request(
    url: str, headers: Dict[str, str], payload: Dict[str, Any]
) -> httpx.Response:
    with httpx.Client(timeout=25.0) as client:
        return client.post(url, headers=headers, json=payload)


def call_gemini_llm(
    query: str,
    retrieved_docs: List[Dict[str, Any]],
    history: List[Dict[str, str]],
    api_key: str,
    model_name: str = DEFAULT_GEMINI_MODEL,
    currency: str = "$",
) -> Tuple[Optional[str], Optional[str], str]:
    """Call Google Gemini generateContent REST API grounded in TF-IDF context."""
    safe_model = _sanitize_model_name(model_name)
    if not api_key:
        return None, "No Google Gemini API key configured.", safe_model

    context_block = "\n".join(
        f"[{i+1}] ({d['source_type']}, TF-IDF relevance {d['score']:.2f}) {d['title']}: {d['content']}"
        for i, d in enumerate(retrieved_docs)
    )

    system_prompt = (
        "You are FinAI Assistant, a clear, sharp personal finance advisor powered by TF-IDF retrieval and Google Gemini. "
        f"Always format currency figures with '{currency}'. "
        "Base every number strictly on the TF-IDF Retrieved Financial Context below. "
        "CRITICAL: When the user asks where they are overspending or what expenses to cut/deduct, ALWAYS inspect the FULL 'Complete Spending Breakdown Ranked Highest to Lowest' first: "
        "1) Point out their ACTUAL #1, #2, and #3 highest expense categories/drivers (including Uncategorised or high discretionary categories, not minor 1-5% items first). "
        "2) Distinguish Essential needs (Rent/Bills/Food) vs Discretionary/Cuttable wants vs Uncategorised transactions that should be classified. "
        "3) Give specific percentage and monthly currency cut targets (using Reduction targets if present) showing how much money they save each month and how it closes any deficit. "
        "Keep answers concise, directly answering the question upfront with clean headings and short bullet points."
    )

    contents: List[Dict[str, Any]] = []
    for msg in history[-8:]:
        role = "model" if msg.get("role") == "assistant" else "user"
        text_val = (msg.get("content") or "").strip()
        if text_val:
            contents.append({"role": role, "parts": [{"text": text_val}]})

    augmented_user_prompt = (
        f"TF-IDF Retrieved Financial Context:\n{context_block}\n\n"
        f"User Question: {query}\n\n"
        "Answer the user's exact question directly with exact top-ranked numbers and concrete monthly savings steps."
    )
    contents.append({"role": "user", "parts": [{"text": augmented_user_prompt}]})

    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 1400,
        },
    }

    models_to_try = [safe_model]
    if safe_model != DEFAULT_GEMINI_MODEL:
        models_to_try.append(DEFAULT_GEMINI_MODEL)

    last_err = None
    for idx, model_candidate in enumerate(models_to_try):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_candidate}:generateContent"
        try:
            resp = _post_gemini_request(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                payload=payload,
            )
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates") or []
                parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
                answer = "".join(p.get("text", "") for p in parts if p.get("text")).strip()
                if answer:
                    return answer, None, model_candidate
                last_err = "Gemini returned an empty response."
                break

            err_msg = f"Gemini API returned HTTP {resp.status_code}"
            try:
                err_json = resp.json()
                err_msg = err_json.get("error", {}).get("message") or err_msg
            except Exception:
                pass
            last_err = err_msg

            # Retry with DEFAULT_GEMINI_MODEL only if this model is deprecated/missing
            should_retry = (
                idx == 0
                and len(models_to_try) > 1
                and ("no longer available" in err_msg.lower() or resp.status_code == 404)
            )
            if not should_retry:
                break
        except Exception as exc:
            last_err = f"Gemini request failed: {exc}"
            break

    return None, last_err, safe_model


def _build_tfidf_fallback_reply(
    query: str,
    retrieved_docs: List[Dict[str, Any]],
    dash: Dict[str, Any],
    currency: str,
    gemini_error: Optional[str],
) -> str:
    sav = dash["savings_summary"]
    score = dash["ai_finance_score"]
    loan = dash["loan_recommendation"]
    counts = dash["counts"]

    lines = ["Here is what I found across your Finco financial records:"]
    top_relevant = [d for d in retrieved_docs if d["score"] > 0][:3]
    if not top_relevant:
        top_relevant = retrieved_docs[:3]

    for doc in top_relevant:
        lines.append(f"- **{doc['title']}**: {doc['content']}")

    if counts["total"] > 0:
        lines.append(
            f"\n**Quick Snapshot:** Monthly savings are **{currency}{sav['monthly_savings']:,.2f}** "
            f"(Income {currency}{sav['monthly_income']:,.2f} / Spend {currency}{sav['monthly_expense']:,.2f}), "
            f"AI Score **{score['score']}/100**, and safe 36-month loan capacity **{currency}{loan['recommended_loan_amount']:,.2f}**."
        )
    else:
        lines.append(
            "\nUpload a CSV/Excel statement on **Home** to unlock personalized transaction, category, and loan breakdowns."
        )

    if gemini_error:
        if gemini_error != "No Google Gemini API key configured.":
            lines.append(
                "\n_Tip: Responding in standard mode right now. If you want even better results, check or add your LLM API key in **AI Settings**._"
            )
        else:
            lines.append(
                "\n_Tip: If you want even better results, you can add any LLM API key in **AI Settings**._"
            )
    return "\n".join(lines)


def generate_chat_response(
    query: str,
    transactions: List[Any],
    categories: List[Category],
    user: User,
    goals: List[SavingsGoal],
    history: List[Dict[str, str]],
    currency: str = "$",
    model_name: str = DEFAULT_GEMINI_MODEL,
    api_key_override: Optional[str] = None,
    top_k: int = 6,
) -> Dict[str, Any]:
    docs, dash = build_user_rag_corpus(
        transactions=transactions,
        categories=categories,
        user=user,
        goals=goals,
        query=query,
        currency=currency,
    )
    retrieved = retrieve_tfidf_context(query=query, docs=docs, top_k=top_k)

    resolved_key = get_gemini_api_key(api_key_override)
    gemini_text, gemini_err, used_model = call_gemini_llm(
        query=query,
        retrieved_docs=retrieved,
        history=history,
        api_key=resolved_key,
        model_name=model_name,
        currency=currency,
    )

    if gemini_text:
        reply = gemini_text
        mode = "gemini_tfidf_rag"
    else:
        reply = _build_tfidf_fallback_reply(
            query=query,
            retrieved_docs=retrieved,
            dash=dash,
            currency=currency,
            gemini_error=gemini_err,
        )
        mode = "tfidf_fallback"

    return {
        "reply": reply,
        "mode": mode,
        "model": used_model,
        "gemini_configured": bool(resolved_key),
        "gemini_error": gemini_err if not gemini_text else None,
        "retrieved_sources": [
            {
                "id": d["id"],
                "source_type": d["source_type"],
                "title": d["title"],
                "snippet": d["content"][:220] + ("..." if len(d["content"]) > 220 else ""),
                "score": d["score"],
            }
            for d in retrieved
        ],
    }
