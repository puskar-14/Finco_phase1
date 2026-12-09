import math
from collections import defaultdict
from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .database import Category, Transaction, User


def _unpack_tx(tx: Any) -> Tuple[date, float, str, str, Optional[str], str]:
    """Support both ORM Transaction instances and lightweight tuple rows."""
    if isinstance(tx, tuple) or (hasattr(tx, "_fields") and not isinstance(tx, Transaction)):
        cls_src = tx[5] if len(tx) > 5 else "ml_model"
        return tx[0], float(tx[1]), tx[2], tx[3], tx[4], cls_src
    return (
        tx.tx_date,
        float(tx.amount),
        tx.tx_type,
        tx.group_status,
        tx.category,
        getattr(tx, "classification_source", "ml_model"),
    )


def _single_pass_aggregate(
    transactions: Iterable[Any],
    categories: List[Category],
    user: User,
) -> Dict:
    """Single-pass aggregation designed to handle 50K+ transactions in milliseconds."""
    cat_meta = {c.name: c for c in categories}

    total_count = 0
    cat_count = 0
    uncat_count = 0
    cat_total_amount = 0.0
    uncat_total_amount = 0.0
    completed_uncat_count = 0
    completed_uncat_amount = 0.0

    detected_income = 0.0
    total_expense = 0.0
    total_cat_expense = 0.0
    total_uncat_expense = 0.0

    expense_count = 0
    expense_sum_sq = 0.0
    essential_exp = 0.0
    discretionary_exp = 0.0
    fast_food_exp = 0.0

    months_set = set()
    date_cache: Dict[date, Tuple[str, str]] = {}

    cat_totals: Dict[str, Dict] = {}
    all_cat_params: Dict[str, Dict] = {}
    daily_map: Dict[str, List[float]] = {}  # iso -> [cat_exp, uncat_exp, total_exp, income]
    monthly_map: Dict[str, List[float]] = {}  # month -> [income, cat_exp, uncat_exp, total_exp]

    for tx in transactions:
        tx_date, amount, tx_type, group_status, category, cls_source = _unpack_tx(tx)
        total_count += 1

        cached = date_cache.get(tx_date)
        if cached is None:
            iso = tx_date.isoformat()
            mon = iso[:7]
            cached = (iso, mon)
            date_cache[tx_date] = cached
        d_str, m_str = cached
        months_set.add(m_str)

        is_cat = group_status == "categorised"
        if is_cat:
            cat_count += 1
            cat_total_amount += amount
            if cls_source in ("user_classified", "user_rule", "admin_rule"):
                completed_uncat_count += 1
                completed_uncat_amount += amount

            p_label = category if category else "Other"
            p_entry = all_cat_params.get(p_label)
            if p_entry is None:
                p_meta = cat_meta.get(p_label)
                p_entry = {
                    "category": p_label,
                    "count": 0,
                    "amount": 0.0,
                    "color": p_meta.color if p_meta else "#6366f1",
                }
                all_cat_params[p_label] = p_entry
            p_entry["count"] += 1
            p_entry["amount"] += amount
        else:
            uncat_count += 1
            uncat_total_amount += amount

        d_arr = daily_map.get(d_str)
        if d_arr is None:
            d_arr = [0.0, 0.0, 0.0, 0.0]
            daily_map[d_str] = d_arr

        m_arr = monthly_map.get(m_str)
        if m_arr is None:
            m_arr = [0.0, 0.0, 0.0, 0.0]
            monthly_map[m_str] = m_arr

        if tx_type == "credit" or category == "Income":
            detected_income += amount
            d_arr[3] += amount
            m_arr[0] += amount
            continue

        # Expense transaction
        total_expense += amount
        expense_count += 1
        expense_sum_sq += amount * amount
        d_arr[2] += amount
        m_arr[3] += amount

        if is_cat:
            total_cat_expense += amount
            d_arr[0] += amount
            m_arr[1] += amount
            label = category if category else "Uncategorised"
        else:
            total_uncat_expense += amount
            d_arr[1] += amount
            m_arr[2] += amount
            label = "Uncategorised"

        if label == "Fast Food":
            fast_food_exp += amount

        meta = cat_meta.get(label) if label != "Uncategorised" else None
        if label != "Uncategorised":
            if meta and meta.is_essential:
                essential_exp += amount
            else:
                discretionary_exp += amount

        c_entry = cat_totals.get(label)
        if c_entry is None:
            c_entry = {
                "category": label,
                "amount": 0.0,
                "count": 0,
                "color": "#94a3b8" if label == "Uncategorised" else (meta.color if meta else "#6366f1"),
                "is_essential": bool(meta.is_essential) if meta else False,
                "group_status": "uncategorised" if label == "Uncategorised" else "categorised",
            }
            cat_totals[label] = c_entry
        c_entry["amount"] += amount
        c_entry["count"] += 1

    months_count = max(1, len(months_set))
    override_val = (
        round(float(user.monthly_income_override), 2)
        if user.monthly_income_override and user.monthly_income_override > 0
        else None
    )
    if total_count == 0:
        base_income = float(override_val or 0.0)
        savings_summary = {
            "months_count": 1,
            "total_credit": 0.0,
            "total_income": base_income,
            "total_expense": 0.0,
            "total_net_balance": 0.0,
            "total_categorised_expense": 0.0,
            "total_uncategorised_expense": 0.0,
            "monthly_income": base_income,
            "avg_monthly_income": 0.0,
            "latest_month_income": 0.0,
            "latest_month_label": None,
            "monthly_income_override": override_val,
            "income_source": "profile" if override_val else "none",
            "monthly_expense": 0.0,
            "monthly_savings": base_income - float(user.existing_monthly_emi or 0.0),
            "savings_rate": 100.0 if base_income > 0 else 0.0,
            "has_detected_income": base_income > 0,
        }
    else:
        avg_detected_income = detected_income / months_count
        if override_val is not None:
            monthly_income = float(override_val)
            total_income = monthly_income * months_count
            has_detected_income = True
            income_source = "profile"
        else:
            total_income = detected_income
            monthly_income = avg_detected_income
            has_detected_income = detected_income > 0
            income_source = "statement_avg" if has_detected_income else "none"

        monthly_expense = total_expense / months_count
        monthly_savings = monthly_income - monthly_expense
        savings_rate = (monthly_savings / monthly_income) * 100.0 if monthly_income > 0 else 0.0
        savings_summary = {
            "months_count": months_count,
            "total_credit": round(detected_income, 2),
            "total_income": round(total_income, 2),
            "total_expense": round(total_expense, 2),
            "total_net_balance": round(detected_income - total_expense, 2),
            "total_categorised_expense": round(total_cat_expense, 2),
            "total_uncategorised_expense": round(total_uncat_expense, 2),
            "monthly_income": round(monthly_income, 2),
            "avg_monthly_income": round(avg_detected_income, 2),
            "latest_month_income": 0.0,
            "latest_month_label": None,
            "monthly_income_override": override_val,
            "income_source": income_source,
            "monthly_expense": round(monthly_expense, 2),
            "monthly_savings": round(monthly_savings, 2),
            "savings_rate": round(savings_rate, 2),
            "has_detected_income": has_detected_income,
        }

    category_breakdown = sorted(
        [{**v, "amount": round(v["amount"], 2)} for v in cat_totals.values()],
        key=lambda x: x["amount"],
        reverse=True,
    )

    total_cat_cnt_for_pct = sum(v["count"] for v in all_cat_params.values()) or 1
    total_cat_amt_for_pct = sum(v["amount"] for v in all_cat_params.values()) or 1.0

    categorised_parameters = sorted(
        [
            {
                **v,
                "amount": round(v["amount"], 2),
                "count_pct": round((v["count"] / total_cat_cnt_for_pct) * 100.0, 2)
                if all_cat_params
                else 0.0,
                "amount_pct": round((v["amount"] / total_cat_amt_for_pct) * 100.0, 2)
                if all_cat_params
                else 0.0,
            }
            for v in all_cat_params.values()
        ],
        key=lambda x: x["count"],
        reverse=True,
    )

    review_pool = uncat_count + completed_uncat_count
    pending_pct = (
        round((uncat_count / review_pool) * 100.0, 1)
        if review_pool > 0
        else 0.0
    )
    classified_pct = (
        round(100.0 - pending_pct, 1)
        if review_pool > 0
        else (100.0 if total_count > 0 else 0.0)
    )
    uncategorised_progress = {
        "pending_count": uncat_count,
        "pending_amount": round(uncat_total_amount, 2),
        "pending_pct": pending_pct,
        "classified_count": completed_uncat_count,
        "classified_amount": round(completed_uncat_amount, 2),
        "classified_pct": classified_pct,
        "completed_count": completed_uncat_count,
        "completed_amount": round(completed_uncat_amount, 2),
        "total_review_pool": review_pool,
        "completion_pct": classified_pct,
        "series": [
            {
                "status": "Pending",
                "count": uncat_count,
                "amount": round(uncat_total_amount, 2),
                "pct": pending_pct,
                "color": "#F59E0B",
            },
            {
                "status": "Classified",
                "count": completed_uncat_count,
                "amount": round(completed_uncat_amount, 2),
                "pct": classified_pct,
                "color": "#00B386",
            },
        ],
    }

    classified_vs_unclassified = [
        {
            "group": "Categorised",
            "count": cat_count,
            "amount": round(cat_total_amount, 2),
            "expense_amount": savings_summary["total_categorised_expense"],
            "color": "#10b981",
        },
        {
            "group": "Uncategorised",
            "count": uncat_count,
            "amount": round(uncat_total_amount, 2),
            "expense_amount": savings_summary["total_uncategorised_expense"],
            "color": "#f59e0b",
        },
    ]

    sorted_days = sorted(daily_map.items(), key=lambda item: item[0])
    if len(sorted_days) > 365:
        sorted_days = sorted_days[-365:]
    daily_series = [
        {
            "date": k,
            "categorised_expense": round(v[0], 2),
            "uncategorised_expense": round(v[1], 2),
            "total_expense": round(v[2], 2),
            "income": round(v[3], 2),
        }
        for k, v in sorted_days
    ]

    monthly_series = []
    for m_str, v in sorted(monthly_map.items(), key=lambda item: item[0]):
        inc = v[0]
        if inc == 0 and user.monthly_income_override:
            inc = float(user.monthly_income_override)
        sav = inc - v[3]
        monthly_series.append(
            {
                "month": m_str,
                "credit_received": round(v[0], 2),
                "income": round(inc, 2),
                "categorised_expense": round(v[1], 2),
                "uncategorised_expense": round(v[2], 2),
                "total_expense": round(v[3], 2),
                "savings": round(sav, 2),
            }
        )

    if monthly_series:
        latest_entry = monthly_series[-1]
        savings_summary["latest_month_income"] = float(latest_entry["credit_received"])
        savings_summary["latest_month_label"] = latest_entry["month"]

    return {
        "total_count": total_count,
        "cat_count": cat_count,
        "uncat_count": uncat_count,
        "savings_summary": savings_summary,
        "category_breakdown": category_breakdown,
        "categorised_parameters": categorised_parameters,
        "uncategorised_progress": uncategorised_progress,
        "classified_vs_unclassified": classified_vs_unclassified,
        "daily_series": daily_series,
        "monthly_series": monthly_series,
        "expense_stats": {
            "expense_count": expense_count,
            "total_expense": total_expense,
            "expense_sum_sq": expense_sum_sq,
            "essential_exp": essential_exp,
            "discretionary_exp": discretionary_exp,
            "fast_food_exp": fast_food_exp,
        },
    }


def _compute_monthly_averages(transactions: List[Any], user: User) -> Dict:
    """Aggregate income, expenses, categorised/uncategorised totals, and monthly savings."""
    return _single_pass_aggregate(transactions, [], user)["savings_summary"]


def _score_from_agg(agg: Dict, user: User) -> Dict:
    total_count = agg["total_count"]
    savings_summary = agg["savings_summary"]
    if total_count == 0:
        return {
            "score": 0,
            "credit_equivalent": 300,
            "grade": "N/A",
            "rating_label": "No Data",
            "sub_scores": [],
            "monthly_expenditure_summary": {
                "months_count": 1,
                "monthly_income": 0.0,
                "monthly_expense": 0.0,
                "monthly_savings": 0.0,
                "savings_rate": 0.0,
                "essential_monthly": 0.0,
                "essential_pct": 0.0,
                "discretionary_monthly": 0.0,
                "discretionary_pct": 0.0,
                "uncategorised_monthly": 0.0,
                "uncategorised_pct": 0.0,
            },
            "top_spending_drivers": [],
            "reduction_targets": [],
            "how_to_save_tips": [
                "Upload your monthly transactions to get a personalized category-by-category savings plan."
            ],
            "total_potential_monthly_savings": 0.0,
            "projected_score": 0,
            "insights": [
                "Upload your transactions (CSV, Excel, or JSON) to generate your AI Finance Score."
            ],
            "recommendations": [
                "Include both income credits and expense debits for the most accurate financial health score."
            ],
        }

    monthly_income = savings_summary["monthly_income"]
    savings_rate = savings_summary["savings_rate"]
    existing_emi = float(user.existing_monthly_emi or 0.0)

    # 1. Savings Rate Score (0..30)
    if not savings_summary["has_detected_income"]:
        savings_pts = 12.0
    elif savings_rate >= 35:
        savings_pts = 30.0
    elif savings_rate >= 20:
        savings_pts = 22.0 + ((savings_rate - 20.0) / 15.0) * 8.0
    elif savings_rate >= 10:
        savings_pts = 14.0 + ((savings_rate - 10.0) / 10.0) * 8.0
    elif savings_rate > 0:
        savings_pts = 6.0 + (savings_rate / 10.0) * 8.0
    else:
        savings_pts = max(0.0, 5.0 + savings_rate * 0.2)

    # 2. Essential vs Discretionary Spend Balance (0..25)
    exp = agg["expense_stats"]
    total_exp = exp["total_expense"] or 1.0
    discretionary_exp = exp["discretionary_exp"]
    fast_food_exp = exp["fast_food_exp"]
    discretionary_ratio = discretionary_exp / total_exp
    if discretionary_ratio <= 0.20:
        spend_balance_pts = 25.0
    elif discretionary_ratio <= 0.35:
        spend_balance_pts = 20.0
    elif discretionary_ratio <= 0.50:
        spend_balance_pts = 14.0
    else:
        spend_balance_pts = max(5.0, 14.0 - (discretionary_ratio - 0.50) * 20.0)

    # 3. Financial Clarity / Categorised Ratio (0..15)
    categorised_ratio = agg["cat_count"] / total_count
    clarity_pts = round(categorised_ratio * 15.0, 1)

    # 4. Spending Consistency & Concentration Control (0..15)
    n_exp = exp["expense_count"]
    if n_exp >= 2:
        mean_a = exp["total_expense"] / n_exp
        var_a = max(0.0, (exp["expense_sum_sq"] / n_exp) - (mean_a * mean_a))
        std_a = math.sqrt(var_a)
        cv = std_a / mean_a if mean_a > 0 else 0.0
        consistency_pts = max(5.0, min(15.0, 15.0 - max(0.0, cv - 0.8) * 4.0))
    else:
        consistency_pts = 10.0

    # 5. Debt / EMI Burden Health (0..15)
    if monthly_income > 0:
        dti = existing_emi / monthly_income
        if dti <= 0.10:
            debt_pts = 15.0
        elif dti <= 0.25:
            debt_pts = 12.0
        elif dti <= 0.40:
            debt_pts = 7.0
        else:
            debt_pts = 2.0
    else:
        debt_pts = 8.0 if existing_emi == 0 else 3.0

    raw_score = savings_pts + spend_balance_pts + clarity_pts + consistency_pts + debt_pts
    score = int(round(max(0.0, min(100.0, raw_score))))
    credit_equivalent = int(round(300 + (score / 100.0) * 600))

    if score >= 85:
        grade, rating_label = "A+", "Excellent"
    elif score >= 75:
        grade, rating_label = "A", "Very Healthy"
    elif score >= 62:
        grade, rating_label = "B", "Good"
    elif score >= 48:
        grade, rating_label = "C", "Fair"
    elif score >= 35:
        grade, rating_label = "D", "Needs Attention"
    else:
        grade, rating_label = "F", "High Risk"

    insights: List[str] = []
    recommendations: List[str] = []

    if not savings_summary["has_detected_income"]:
        insights.append(
            "No income/credit transactions detected yet; set your monthly income in the Loan & Profile panel or upload salary credits for full accuracy."
        )
        recommendations.append("Upload income credits or enter your monthly income to unlock exact savings-rate scoring.")
    else:
        insights.append(
            f"Your monthly savings rate is {savings_rate:.1f}% (${savings_summary['monthly_savings']:,.2f}/month saved from ${monthly_income:,.2f} income)."
        )
        if savings_rate < 20:
            recommendations.append(
                "Target at least a 20% monthly savings rate by trimming discretionary spending."
            )

    uncat_count = agg["uncat_count"]
    if uncat_count > 0:
        insights.append(
            f"{uncat_count} transaction(s) are currently uncategorised, reducing your Financial Clarity score."
        )
        recommendations.append(
            "Classify your uncategorised transactions in the Uncategorised tab to improve your AI score and train the ML model."
        )
    else:
        insights.append("100% of your uploaded transactions are classified for complete visibility.")

    if fast_food_exp / total_exp > 0.12:
        recommendations.append(
            f"Fast Food accounts for {(fast_food_exp / total_exp) * 100:.1f}% of expenses (${fast_food_exp:,.2f}); shifting half to home-cooked Food could lift your savings."
        )

    if discretionary_ratio > 0.35:
        insights.append(
            f"Discretionary spending makes up {discretionary_ratio * 100:.1f}% of total expenses."
        )
        recommendations.append(
            "Cap discretionary categories (Fast Food, Hotel, Entertainment, Shopping) under 30% of total spending."
        )

    if not recommendations:
        recommendations.append(
            "Maintain your current budget discipline and consider channeling surplus savings into emergency reserves or low-risk investments."
        )

    # Real-time Monthly Expenditure Breakdown: where money goes most & where to reduce
    months_count = max(1, savings_summary["months_count"])
    monthly_expense = savings_summary["monthly_expense"]
    essential_monthly = round(exp["essential_exp"] / months_count, 2)
    discretionary_monthly = round(discretionary_exp / months_count, 2)
    uncat_monthly = round(
        savings_summary["total_uncategorised_expense"] / months_count, 2
    )
    denom_monthly = monthly_expense if monthly_expense > 0 else 1.0

    top_spending_drivers: List[Dict] = []
    reduction_targets: List[Dict] = []
    how_to_save_tips: List[str] = []
    total_potential_monthly_savings = 0.0

    for item in agg["category_breakdown"]:
        cat_name = item["category"]
        cat_monthly = round(item["amount"] / months_count, 2)
        share_pct = round((cat_monthly / denom_monthly) * 100.0, 1)

        if cat_name == "Uncategorised":
            status_note = "Needs Review"
        elif not item["is_essential"] and share_pct >= 10:
            status_note = "High Discretionary"
        elif item["is_essential"]:
            status_note = "Essential"
        else:
            status_note = "Discretionary"

        if len(top_spending_drivers) < 6:
            top_spending_drivers.append(
                {
                    "category": cat_name,
                    "monthly_amount": cat_monthly,
                    "total_amount": item["amount"],
                    "share_pct": share_pct,
                    "count": item["count"],
                    "color": item["color"],
                    "is_essential": item["is_essential"],
                    "status_note": status_note,
                }
            )

        # Build concrete reduction recommendations based on actual category monthly spend
        if cat_name == "Fast Food" and cat_monthly > 0 and share_pct >= 4:
            cut_pct = 40
            save_amt = round(cat_monthly * 0.40, 2)
            total_potential_monthly_savings += save_amt
            reduction_targets.append(
                {
                    "category": "Fast Food",
                    "current_monthly": cat_monthly,
                    "share_pct": share_pct,
                    "recommended_cut_pct": cut_pct,
                    "target_monthly": round(cat_monthly - save_amt, 2),
                    "monthly_savings": save_amt,
                    "color": item["color"],
                    "action": "Cut quick-service / delivery / street fast food by 40% and shift to home-cooked meals.",
                }
            )
        elif cat_name == "Food" and share_pct >= 20:
            cut_pct = 15
            save_amt = round(cat_monthly * 0.15, 2)
            total_potential_monthly_savings += save_amt
            reduction_targets.append(
                {
                    "category": "Food",
                    "current_monthly": cat_monthly,
                    "share_pct": share_pct,
                    "recommended_cut_pct": cut_pct,
                    "target_monthly": round(cat_monthly - save_amt, 2),
                    "monthly_savings": save_amt,
                    "color": item["color"],
                    "action": "Use weekly meal planning and bulk grocery shopping to trim restaurant & grocery waste by 15%.",
                }
            )
        elif cat_name in ("Hotel", "Entertainment", "Shopping") and share_pct >= 7:
            cut_pct = 25
            save_amt = round(cat_monthly * 0.25, 2)
            total_potential_monthly_savings += save_amt
            reduction_targets.append(
                {
                    "category": cat_name,
                    "current_monthly": cat_monthly,
                    "share_pct": share_pct,
                    "recommended_cut_pct": cut_pct,
                    "target_monthly": round(cat_monthly - save_amt, 2),
                    "monthly_savings": save_amt,
                    "color": item["color"],
                    "action": f"Apply a 48-hour cooling-off rule and monthly cap to cut {cat_name} spend by 25%.",
                }
            )
        elif cat_name == "People" and share_pct >= 12:
            cut_pct = 20
            save_amt = round(cat_monthly * 0.20, 2)
            total_potential_monthly_savings += save_amt
            reduction_targets.append(
                {
                    "category": "People",
                    "current_monthly": cat_monthly,
                    "share_pct": share_pct,
                    "recommended_cut_pct": cut_pct,
                    "target_monthly": round(cat_monthly - save_amt, 2),
                    "monthly_savings": save_amt,
                    "color": item["color"],
                    "action": "Set a monthly peer/family transfer budget and track split reimbursements.",
                }
            )
        elif cat_name == "Bills" and share_pct >= 18:
            cut_pct = 10
            save_amt = round(cat_monthly * 0.10, 2)
            total_potential_monthly_savings += save_amt
            reduction_targets.append(
                {
                    "category": "Bills",
                    "current_monthly": cat_monthly,
                    "share_pct": share_pct,
                    "recommended_cut_pct": cut_pct,
                    "target_monthly": round(cat_monthly - save_amt, 2),
                    "monthly_savings": save_amt,
                    "color": item["color"],
                    "action": "Audit recurring OTT, mobile, and broadband plans to cut unused subscriptions by 10%.",
                }
            )

    reduction_targets.sort(key=lambda r: r["monthly_savings"], reverse=True)
    total_potential_monthly_savings = round(total_potential_monthly_savings, 2)

    # How to save money tips tailored to 50/30/20 rule and actual drivers
    if top_spending_drivers:
        top_one = top_spending_drivers[0]
        how_to_save_tips.append(
            f"Biggest expenditure driver: {top_one['category']} takes {top_one['share_pct']}% of your monthly spending."
        )
    if discretionary_ratio > 0.30:
        how_to_save_tips.append(
            f"50/30/20 Alert: Discretionary wants are {round(discretionary_ratio * 100, 1)}% of spend (recommended <= 30%)."
        )
    if savings_summary["has_detected_income"] and savings_rate < 20:
        how_to_save_tips.append(
            f"Automate a 20% salary sweep on payday before spending; your current savings rate is {savings_rate:.1f}%."
        )
    elif savings_summary["has_detected_income"]:
        how_to_save_tips.append(
            f"Keep sweeping your {savings_rate:.1f}% monthly surplus into an emergency fund (6x monthly spend) or SIP."
        )
    if uncat_count > 0:
        how_to_save_tips.append(
            f"Classify {uncat_count:,} uncategorised transactions to uncover hidden leaks and gain +{round(15.0 - clarity_pts, 1)} Clarity points."
        )

    # Project AI score if user executes reduction targets + classifies uncategorised rows
    projected_savings_pts = savings_pts
    if monthly_income > 0 and total_potential_monthly_savings > 0:
        new_rate = ((savings_summary["monthly_savings"] + total_potential_monthly_savings) / monthly_income) * 100.0
        if new_rate >= 35:
            projected_savings_pts = 30.0
        elif new_rate >= 20:
            projected_savings_pts = 22.0 + ((new_rate - 20.0) / 15.0) * 8.0
        elif new_rate >= 10:
            projected_savings_pts = 14.0 + ((new_rate - 10.0) / 10.0) * 8.0
    projected_spend_pts = min(25.0, spend_balance_pts + (4.0 if reduction_targets else 0.0))
    projected_score = int(
        round(
            min(
                100.0,
                projected_savings_pts + projected_spend_pts + 15.0 + consistency_pts + debt_pts,
            )
        )
    )

    return {
        "score": score,
        "credit_equivalent": credit_equivalent,
        "grade": grade,
        "rating_label": rating_label,
        "sub_scores": [
            {"name": "Savings Rate", "score": round(savings_pts, 1), "max": 30},
            {"name": "Essential vs Discretionary", "score": round(spend_balance_pts, 1), "max": 25},
            {"name": "Transaction Clarity", "score": round(clarity_pts, 1), "max": 15},
            {"name": "Spending Consistency", "score": round(consistency_pts, 1), "max": 15},
            {"name": "Debt Burden Control", "score": round(debt_pts, 1), "max": 15},
        ],
        "monthly_expenditure_summary": {
            "months_count": months_count,
            "monthly_income": monthly_income,
            "avg_monthly_income": savings_summary.get("avg_monthly_income", monthly_income),
            "latest_month_income": savings_summary.get("latest_month_income", 0.0),
            "latest_month_label": savings_summary.get("latest_month_label"),
            "income_source": savings_summary.get("income_source", "none"),
            "monthly_expense": monthly_expense,
            "monthly_savings": savings_summary["monthly_savings"],
            "savings_rate": savings_rate,
            "essential_monthly": essential_monthly,
            "essential_pct": round((essential_monthly / denom_monthly) * 100.0, 1) if monthly_expense > 0 else 0.0,
            "discretionary_monthly": discretionary_monthly,
            "discretionary_pct": round((discretionary_monthly / denom_monthly) * 100.0, 1) if monthly_expense > 0 else 0.0,
            "uncategorised_monthly": uncat_monthly,
            "uncategorised_pct": round((uncat_monthly / denom_monthly) * 100.0, 1) if monthly_expense > 0 else 0.0,
        },
        "top_spending_drivers": top_spending_drivers,
        "reduction_targets": reduction_targets,
        "how_to_save_tips": how_to_save_tips,
        "total_potential_monthly_savings": total_potential_monthly_savings,
        "projected_score": max(score, projected_score),
        "insights": insights,
        "recommendations": recommendations,
    }


def build_analytics_dashboard(
    transactions: List[Any],
    categories: List[Category],
    user: User,
    currency: str = "$",
) -> Dict:
    agg = _single_pass_aggregate(transactions, categories, user)
    ai_score = _score_from_agg(agg, user)
    loan_advice = compute_loan_recommendation(
        user=user,
        savings_summary=agg["savings_summary"],
        ai_score=ai_score["score"],
        category_breakdown=agg["category_breakdown"],
        currency=currency,
    )

    return {
        "counts": {
            "total": agg["total_count"],
            "categorised": agg["cat_count"],
            "uncategorised": agg["uncat_count"],
        },
        "savings_summary": agg["savings_summary"],
        "category_breakdown": agg["category_breakdown"],
        "categorised_parameters": agg["categorised_parameters"],
        "uncategorised_progress": agg["uncategorised_progress"],
        "classified_vs_unclassified": agg["classified_vs_unclassified"],
        "daily_series": agg["daily_series"],
        "monthly_series": agg["monthly_series"],
        "ai_finance_score": ai_score,
        "loan_recommendation": loan_advice,
    }


def compute_ai_finance_score(
    transactions: List[Any],
    categories: List[Category],
    user: User,
    savings_summary: Optional[Dict] = None,
    category_breakdown: Optional[List[Dict]] = None,
) -> Dict:
    agg = _single_pass_aggregate(transactions, categories, user)
    return _score_from_agg(agg, user)


def _principal_from_emi(emi: float, annual_rate_pct: float, months: int) -> float:
    if emi <= 0 or months <= 0:
        return 0.0
    r = (annual_rate_pct / 100.0) / 12.0
    if r == 0:
        return emi * months
    factor = (1 + r) ** months
    return emi * (factor - 1) / (r * factor)


def _emi_from_principal(principal: float, annual_rate_pct: float, months: int) -> float:
    if principal <= 0 or months <= 0:
        return 0.0
    r = (annual_rate_pct / 100.0) / 12.0
    if r == 0:
        return principal / months
    factor = (1 + r) ** months
    return principal * r * factor / (factor - 1)


def _plan_category_expense_cuts(
    extra_savings_needed: float,
    category_breakdown: List[Dict],
    months_count: int,
) -> List[Dict]:
    """Recommend realistic category-level spending caps to close a monthly savings gap."""
    if extra_savings_needed <= 0 or not category_breakdown:
        return []

    priority_order = {
        "Shopping": (1, 30),
        "Fast Food": (2, 35),
        "Entertainment": (3, 30),
        "Hotel": (4, 30),
        "People": (5, 25),
        "Food": (6, 15),
        "Travel": (7, 15),
        "Bills": (8, 10),
    }

    adjustable = []
    for c in category_breakdown:
        name = c["category"]
        if name in ("Rent", "Healthcare", "Uncategorised", "Income"):
            continue
        monthly_amt = round(c["amount"] / max(1, months_count), 2)
        if monthly_amt <= 0:
            continue
        if name in priority_order:
            rank, max_cut = priority_order[name]
        elif not c.get("is_essential", False):
            rank, max_cut = (5, 25)
        else:
            rank, max_cut = (9, 10)
        adjustable.append((rank, -monthly_amt, name, monthly_amt, max_cut, c.get("color", "#6366f1")))

    adjustable.sort()
    if not adjustable:
        return []

    chosen_cuts = {item[2]: 0 for item in adjustable}
    saved_so_far = 0.0

    # Step up in 5% increments (starting at 10%) so suggestions look natural like "10%", "15%", "20%"
    for step_pct in (10, 15, 20, 25, 30, 35):
        if saved_so_far >= extra_savings_needed:
            break
        for rank, _neg, name, monthly_amt, max_cut, _color in adjustable:
            if saved_so_far >= extra_savings_needed:
                break
            if step_pct > max_cut:
                continue
            if rank >= 6 and step_pct == 10 and any(a[0] <= 5 for a in adjustable):
                continue
            prev_pct = chosen_cuts[name]
            if step_pct > prev_pct:
                delta = round(monthly_amt * ((step_pct - prev_pct) / 100.0), 2)
                chosen_cuts[name] = step_pct
                saved_so_far += delta

    expense_limits: List[Dict] = []
    for _rank, _neg, name, monthly_amt, _max_cut, color in adjustable:
        pct = chosen_cuts[name]
        if pct > 0:
            saved = round(monthly_amt * (pct / 100.0), 2)
            expense_limits.append(
                {
                    "category": name,
                    "current_monthly": monthly_amt,
                    "limit_pct": pct,
                    "new_monthly_limit": round(monthly_amt - saved, 2),
                    "monthly_saved": saved,
                    "color": color,
                }
            )
    return expense_limits


def _build_loan_repayment_plan(
    req_emi: float,
    net_free_savings: float,
    monthly_income: float,
    category_breakdown: List[Dict],
    months_count: int,
    desired_loan_amount: float,
    annual_interest_rate: float,
    tenure_months: int,
    desired_savings_while_loan: Optional[float] = None,
) -> Dict:
    """Calculate how a user can repay a loan while hitting their desired monthly savings goal."""
    if desired_savings_while_loan is not None and desired_savings_while_loan >= 0:
        if req_emi > 0:
            target_monthly_savings = round(req_emi + desired_savings_while_loan, 2)
        else:
            target_monthly_savings = round(desired_savings_while_loan, 2)
    elif req_emi > 0:
        # Auto safety buffer: keep EMI <= 55% of savings (45% emergency cushion)
        target_monthly_savings = round(max(req_emi * 1.4, req_emi / 0.55), 2)
    else:
        target_monthly_savings = round(max(500.0, monthly_income * 0.15), 2)

    extra_savings_needed = round(max(0.0, target_monthly_savings - net_free_savings), 2)
    min_emi_shortfall = round(max(0.0, req_emi - max(0.0, net_free_savings)), 2) if req_emi > 0 else extra_savings_needed

    expense_limits = _plan_category_expense_cuts(
        extra_savings_needed=extra_savings_needed,
        category_breakdown=category_breakdown,
        months_count=months_count,
    )

    total_planned_saved = round(sum(x["monthly_saved"] for x in expense_limits), 2)
    new_projected_savings = round(net_free_savings + total_planned_saved, 2)
    remaining_gap = round(max(0.0, extra_savings_needed - total_planned_saved), 2)
    post_emi_after_plan = round(new_projected_savings - req_emi, 2) if req_emi > 0 else new_projected_savings
    can_repay_with_plan = (
        new_projected_savings >= req_emi and post_emi_after_plan >= 0
        if req_emi > 0
        else new_projected_savings >= target_monthly_savings
    )

    longer_tenure_emi = None
    if desired_loan_amount > 0 and tenure_months < 60:
        longer_tenure_emi = round(
            _emi_from_principal(desired_loan_amount, annual_interest_rate, 60), 2
        )

    return {
        "required_emi": req_emi,
        "desired_savings_while_loan": desired_savings_while_loan,
        "current_net_savings": round(net_free_savings, 2),
        "target_monthly_savings": target_monthly_savings,
        "extra_savings_needed": extra_savings_needed,
        "minimum_emi_shortfall": min_emi_shortfall,
        "expense_limits": expense_limits,
        "total_planned_monthly_saved": total_planned_saved,
        "new_projected_savings": new_projected_savings,
        "post_emi_after_plan": post_emi_after_plan,
        "remaining_gap": remaining_gap,
        "can_repay_with_plan": can_repay_with_plan,
        "longer_tenure_60m_emi": longer_tenure_emi,
    }


def compute_loan_recommendation(
    user: User,
    savings_summary: Dict,
    ai_score: int,
    category_breakdown: List[Dict],
    tenure_months: int = 36,
    annual_interest_rate: float = 10.5,
    desired_loan_amount: Optional[float] = None,
    desired_savings_while_loan: Optional[float] = None,
    currency: str = "$",
) -> Dict:
    monthly_income = savings_summary["monthly_income"]
    monthly_expense = savings_summary["monthly_expense"]
    monthly_savings = savings_summary["monthly_savings"]
    savings_rate = savings_summary["savings_rate"]
    existing_emi = float(user.existing_monthly_emi or 0.0)
    net_free_savings = monthly_savings - existing_emi

    # Safe EMI allows keeping 60% of free monthly savings as cushion, and keeps total DTI <= 35% of income
    if monthly_income <= 0 or net_free_savings <= 50:
        can_take_loan = False
        eligibility_status = "Not Recommended"
        safe_monthly_emi = 0.0
        max_monthly_emi = 0.0
        reason = (
            "Your current monthly savings after expenses and existing EMIs are insufficient to safely service a new loan."
            if monthly_income > 0
            else "No monthly income data available. Upload income credits or enter your monthly income to calculate safe loan capacity."
        )
    else:
        savings_based_safe_emi = net_free_savings * 0.40
        income_based_safe_emi = max(0.0, monthly_income * 0.35 - existing_emi)
        safe_monthly_emi = round(min(savings_based_safe_emi, income_based_safe_emi), 2)

        savings_based_max_emi = net_free_savings * 0.55
        income_based_max_emi = max(0.0, monthly_income * 0.45 - existing_emi)
        max_monthly_emi = round(min(savings_based_max_emi, income_based_max_emi), 2)

        if safe_monthly_emi < 50 or savings_rate < 5 or ai_score < 35:
            can_take_loan = False
            eligibility_status = "Not Recommended"
            safe_monthly_emi = 0.0
            max_monthly_emi = 0.0
            reason = (
                f"With a savings rate of {savings_rate:.1f}% and net free savings of {currency}{net_free_savings:,.2f}/mo, taking a loan risks repayment stress. Build a 10%+ savings buffer first."
            )
        elif savings_rate < 15 or ai_score < 55:
            can_take_loan = True
            eligibility_status = "Conditional (Small Loan Only)"
            reason = (
                f"You save {currency}{net_free_savings:,.2f}/month ({savings_rate:.1f}% savings rate). You can comfortably repay a modest EMI up to {currency}{safe_monthly_emi:,.2f}/month while keeping {currency}{net_free_savings - safe_monthly_emi:,.2f}/month in reserve."
            )
        else:
            can_take_loan = True
            eligibility_status = "Eligible (Strong Repayment Capacity)"
            reason = (
                f"Based on your {currency}{net_free_savings:,.2f}/month net savings ({savings_rate:.1f}% savings rate) and AI Finance Score of {ai_score}/100, you can safely repay up to {currency}{safe_monthly_emi:,.2f}/month without disrupting your savings cushion."
            )

    recommended_loan_amount = round(
        _principal_from_emi(safe_monthly_emi, annual_interest_rate, tenure_months), 2
    )
    max_loan_amount = round(
        _principal_from_emi(max_monthly_emi, annual_interest_rate, tenure_months), 2
    )

    custom_savings_capacity = None
    if desired_savings_while_loan is not None and desired_savings_while_loan >= 0:
        avail_emi = round(max(0.0, net_free_savings - desired_savings_while_loan), 2)
        avail_loan = round(
            _principal_from_emi(avail_emi, annual_interest_rate, tenure_months), 2
        )
        custom_savings_capacity = {
            "desired_savings_while_loan": round(desired_savings_while_loan, 2),
            "available_emi": avail_emi,
            "affordable_loan_amount": avail_loan,
        }

    tenure_options = []
    for months in (12, 24, 36, 48, 60):
        rec_amt = round(_principal_from_emi(safe_monthly_emi, annual_interest_rate, months), 2)
        total_payable = round(safe_monthly_emi * months, 2)
        total_interest = round(max(0.0, total_payable - rec_amt), 2)
        tenure_options.append(
            {
                "tenure_months": months,
                "recommended_loan_amount": rec_amt,
                "monthly_emi": safe_monthly_emi,
                "total_interest": total_interest,
                "post_emi_monthly_savings": round(max(0.0, net_free_savings - safe_monthly_emi), 2),
            }
        )

    desired_loan_evaluation = None
    if desired_loan_amount is not None and desired_loan_amount > 0:
        req_emi = round(_emi_from_principal(desired_loan_amount, annual_interest_rate, tenure_months), 2)
        leftover = round(net_free_savings - req_emi, 2)
        repayment_plan = None

        if desired_savings_while_loan is not None and desired_savings_while_loan >= 0:
            if leftover >= desired_savings_while_loan:
                verdict = (
                    "Safe & Affordable"
                    if can_take_loan and req_emi <= safe_monthly_emi
                    else "Meets Your Savings Goal"
                )
                note = (
                    f"Required EMI ({currency}{req_emi:,.2f}/mo) leaves {currency}{leftover:,.2f}/mo saved — meeting your {currency}{desired_savings_while_loan:,.2f}/mo savings goal during the loan."
                )
            else:
                verdict = "Too Risky" if leftover < 0 else "Short of Your Savings Goal"
                shortfall = round((req_emi + desired_savings_while_loan) - net_free_savings, 2)
                note = (
                    f"To pay the {currency}{req_emi:,.2f}/mo EMI AND still save {currency}{desired_savings_while_loan:,.2f}/mo, you need {currency}{shortfall:,.2f}/mo more in savings."
                )
                repayment_plan = _build_loan_repayment_plan(
                    req_emi=req_emi,
                    net_free_savings=net_free_savings,
                    monthly_income=monthly_income,
                    category_breakdown=category_breakdown,
                    months_count=savings_summary["months_count"],
                    desired_loan_amount=desired_loan_amount,
                    annual_interest_rate=annual_interest_rate,
                    tenure_months=tenure_months,
                    desired_savings_while_loan=desired_savings_while_loan,
                )
        else:
            if not can_take_loan or req_emi > max_monthly_emi:
                verdict = "Too Risky"
                note = f"Required EMI ({currency}{req_emi:,.2f}/mo) exceeds your safe repayment capacity ({currency}{safe_monthly_emi:,.2f}/mo)."
            elif req_emi > safe_monthly_emi:
                verdict = "Stretch / Caution"
                note = f"Required EMI ({currency}{req_emi:,.2f}/mo) leaves only {currency}{leftover:,.2f}/mo in savings. Consider borrowing {currency}{recommended_loan_amount:,.2f} or extending tenure."
            else:
                verdict = "Safe & Affordable"
                note = f"Required EMI ({currency}{req_emi:,.2f}/mo) fits comfortably inside your safe limit, leaving {currency}{leftover:,.2f}/mo saved."

            if verdict in ("Too Risky", "Stretch / Caution"):
                repayment_plan = _build_loan_repayment_plan(
                    req_emi=req_emi,
                    net_free_savings=net_free_savings,
                    monthly_income=monthly_income,
                    category_breakdown=category_breakdown,
                    months_count=savings_summary["months_count"],
                    desired_loan_amount=desired_loan_amount,
                    annual_interest_rate=annual_interest_rate,
                    tenure_months=tenure_months,
                )

        desired_loan_evaluation = {
            "desired_amount": round(desired_loan_amount, 2),
            "tenure_months": tenure_months,
            "annual_interest_rate": annual_interest_rate,
            "estimated_emi": req_emi,
            "post_emi_savings": leftover,
            "verdict": verdict,
            "note": note,
            "repayment_plan": repayment_plan,
        }

    general_repayment_plan = None
    if (not can_take_loan or (desired_savings_while_loan is not None and desired_savings_while_loan > net_free_savings)) and not desired_loan_evaluation:
        general_repayment_plan = _build_loan_repayment_plan(
            req_emi=0.0,
            net_free_savings=net_free_savings,
            monthly_income=monthly_income,
            category_breakdown=category_breakdown,
            months_count=savings_summary["months_count"],
            desired_loan_amount=0.0,
            annual_interest_rate=annual_interest_rate,
            tenure_months=tenure_months,
            desired_savings_while_loan=desired_savings_while_loan,
        )

    # Find highest discretionary spend to show how much extra loan power trimming it unlocks
    discretionary_cats = [
        c for c in category_breakdown if not c["is_essential"] and c["category"] != "Uncategorised"
    ]
    boost_tip = None
    if discretionary_cats:
        top_disc = discretionary_cats[0]
        monthly_disc = top_disc["amount"] / max(1, savings_summary["months_count"])
        potential_save = round(monthly_disc * 0.30, 2)
        if potential_save > 10:
            extra_loan = round(
                _principal_from_emi(potential_save * 0.40, annual_interest_rate, tenure_months), 2
            )
            boost_tip = f"Cutting {top_disc['category']} by 30% (+{currency}{potential_save:,.2f}/mo saved) adds ~{currency}{extra_loan:,.2f} in safe borrowing capacity."

    return {
        "can_take_loan": can_take_loan,
        "eligibility_status": eligibility_status,
        "reason": reason,
        "monthly_income": monthly_income,
        "avg_monthly_income": savings_summary.get("avg_monthly_income", monthly_income),
        "latest_month_income": savings_summary.get("latest_month_income", 0.0),
        "latest_month_label": savings_summary.get("latest_month_label"),
        "income_source": savings_summary.get("income_source", "none"),
        "months_count": savings_summary.get("months_count", 1),
        "monthly_expense": monthly_expense,
        "monthly_savings": monthly_savings,
        "existing_monthly_emi": existing_emi,
        "net_free_savings": round(net_free_savings, 2),
        "savings_rate": savings_rate,
        "safe_monthly_emi": safe_monthly_emi,
        "max_monthly_emi": max_monthly_emi,
        "recommended_loan_amount": recommended_loan_amount,
        "max_loan_amount": max_loan_amount,
        "tenure_months": tenure_months,
        "annual_interest_rate": annual_interest_rate,
        "post_emi_monthly_savings": round(max(0.0, net_free_savings - safe_monthly_emi), 2),
        "tenure_options": tenure_options,
        "custom_savings_capacity": custom_savings_capacity,
        "desired_loan_evaluation": desired_loan_evaluation,
        "general_repayment_plan": general_repayment_plan,
        "boost_tip": boost_tip,
    }


def resolve_goal_duration_months(
    period_type: str = "yearly",
    duration_months: Optional[int] = None,
    target_date: Optional[date] = None,
) -> int:
    """Resolve effective number of months for a financial goal."""
    if target_date is not None:
        today = date.today()
        diff = (target_date.year - today.year) * 12 + (target_date.month - today.month)
        if target_date.day > today.day:
            diff += 1
        return max(1, diff)
    if duration_months is not None and duration_months >= 1:
        return int(duration_months)
    defaults = {"monthly": 1, "quarterly": 3, "yearly": 12, "custom": 6}
    return defaults.get((period_type or "yearly").lower(), 12)


def compute_goal_breakdown(
    user: User,
    savings_summary: Dict,
    category_breakdown: List[Dict],
    target_amount: float,
    current_amount: float = 0.0,
    period_type: str = "yearly",
    duration_months: Optional[int] = None,
    target_date: Optional[date] = None,
    funding_mode: str = "piggybank",
    deduction_day: Optional[int] = None,
    auto_deduct_amount: Optional[float] = None,
    lock_policy: str = "emergency_flexible",
    other_goals_monthly_commitment: float = 0.0,
    currency: str = "$",
) -> Dict:
    """Build a complete monthly/weekly/daily savings breakdown and category-cut plan for a goal."""
    effective_months = resolve_goal_duration_months(
        period_type=period_type,
        duration_months=duration_months,
        target_date=target_date,
    )
    target_amt = round(max(0.0, float(target_amount or 0.0)), 2)
    collected = round(max(0.0, float(current_amount or 0.0)), 2)
    remaining_amount = round(max(0.0, target_amt - collected), 2)
    progress_pct = round(min(100.0, (collected / target_amt) * 100.0), 1) if target_amt > 0 else 0.0

    monthly_required = round(remaining_amount / effective_months, 2) if remaining_amount > 0 else 0.0
    if funding_mode == "auto_deduct" and auto_deduct_amount is not None and auto_deduct_amount > 0:
        planned_monthly_contribution = (
            round(min(remaining_amount, float(auto_deduct_amount)), 2)
            if remaining_amount > 0
            else 0.0
        )
        estimated_months_to_finish = (
            max(1, math.ceil(remaining_amount / planned_monthly_contribution))
            if planned_monthly_contribution > 0
            else 0
        )
    else:
        planned_monthly_contribution = monthly_required
        estimated_months_to_finish = effective_months if remaining_amount > 0 else 0

    weekly_required = (
        round(remaining_amount / max(1.0, effective_months * 4.33), 2)
        if remaining_amount > 0
        else 0.0
    )
    daily_required = (
        round(remaining_amount / max(1, effective_months * 30), 2)
        if remaining_amount > 0
        else 0.0
    )

    monthly_savings = float(savings_summary.get("monthly_savings", 0.0) or 0.0)
    existing_emi = float(getattr(user, "existing_monthly_emi", 0.0) or 0.0)
    net_free_savings = round(monthly_savings - existing_emi, 2)
    available_for_this_goal = round(net_free_savings - float(other_goals_monthly_commitment or 0.0), 2)

    shortfall_per_month = (
        round(max(0.0, planned_monthly_contribution - max(0.0, available_for_this_goal)), 2)
        if remaining_amount > 0
        else 0.0
    )
    post_goal_leftover = round(available_for_this_goal - planned_monthly_contribution, 2)

    if remaining_amount <= 0:
        affordability_status = "Goal Reached"
        summary = f"Target of {currency}{target_amt:,.2f} is 100% covered and ready."
    elif available_for_this_goal <= 0 or shortfall_per_month > 0:
        affordability_status = "Needs Expense Cuts"
        summary = (
            f"Saving {currency}{planned_monthly_contribution:,.2f}/mo requires "
            f"{currency}{shortfall_per_month:,.2f}/mo more than your current free savings "
            f"({currency}{max(0.0, available_for_this_goal):,.2f}/mo available)."
        )
    elif planned_monthly_contribution <= available_for_this_goal * 0.65:
        affordability_status = "Comfortable Fit"
        summary = (
            f"Saving {currency}{planned_monthly_contribution:,.2f}/mo fits comfortably — "
            f"leaving {currency}{post_goal_leftover:,.2f}/mo free cushion."
        )
    else:
        affordability_status = "Tight but Achievable"
        summary = (
            f"Saving {currency}{planned_monthly_contribution:,.2f}/mo uses most of your spare savings, "
            f"leaving {currency}{post_goal_leftover:,.2f}/mo cushion."
        )

    expense_limits = _plan_category_expense_cuts(
        extra_savings_needed=shortfall_per_month,
        category_breakdown=category_breakdown,
        months_count=int(savings_summary.get("months_count", 1) or 1),
    )
    total_planned_monthly_saved = round(sum(x["monthly_saved"] for x in expense_limits), 2)
    remaining_gap = round(max(0.0, shortfall_per_month - total_planned_monthly_saved), 2)
    can_fund_with_cuts = (available_for_this_goal + total_planned_monthly_saved) >= planned_monthly_contribution

    milestones: List[Dict] = []
    if remaining_amount > 0 and planned_monthly_contribution > 0:
        steps = max(1, min(12, estimated_months_to_finish))
        step_size = max(1, math.ceil(estimated_months_to_finish / steps))
        cum = collected
        for m in range(step_size, estimated_months_to_finish + 1, step_size):
            added = round(min(target_amt - cum, planned_monthly_contribution * step_size), 2)
            cum = round(min(target_amt, cum + added), 2)
            milestones.append(
                {
                    "month_index": m,
                    "label": f"Month {m}",
                    "cumulative_amount": cum,
                    "progress_pct": round((cum / target_amt) * 100.0, 1) if target_amt > 0 else 100.0,
                }
            )
            if cum >= target_amt:
                break
        if (not milestones or milestones[-1]["cumulative_amount"] < target_amt) and target_amt > 0:
            milestones.append(
                {
                    "month_index": estimated_months_to_finish,
                    "label": f"Month {estimated_months_to_finish}",
                    "cumulative_amount": target_amt,
                    "progress_pct": 100.0,
                }
            )

    lock_summary = (
        "Locked Vault: Withdrawals are strictly blocked until 100% of the target amount is collected."
        if lock_policy == "locked"
        else "Emergency Flexible: You can partially or completely withdraw all collected money at any time."
    )

    funding_summary = (
        f"Auto-Deduct: Deducts {currency}{planned_monthly_contribution:,.2f} from your account on day {deduction_day or 1} of every month."
        if funding_mode == "auto_deduct"
        else "Piggybank Mode: Add manual deposits anytime until the full target is covered."
    )

    return {
        "effective_months": effective_months,
        "estimated_months_to_finish": estimated_months_to_finish,
        "target_amount": target_amt,
        "current_amount": collected,
        "remaining_amount": remaining_amount,
        "progress_pct": progress_pct,
        "monthly_required": monthly_required,
        "planned_monthly_contribution": planned_monthly_contribution,
        "weekly_required": weekly_required,
        "daily_required": daily_required,
        "net_free_savings": net_free_savings,
        "available_for_this_goal": available_for_this_goal,
        "shortfall_per_month": shortfall_per_month,
        "post_goal_leftover": post_goal_leftover,
        "affordability_status": affordability_status,
        "summary": summary,
        "lock_summary": lock_summary,
        "funding_summary": funding_summary,
        "expense_limits": expense_limits,
        "total_planned_monthly_saved": total_planned_monthly_saved,
        "remaining_gap": remaining_gap,
        "can_fund_with_cuts": can_fund_with_cuts,
        "milestones": milestones,
    }
