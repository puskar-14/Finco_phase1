from app.ml_classifier import TransactionMLClassifier
from app.analytics import compute_loan_recommendation


def test_ml_classifier_splits_categorised_and_uncategorised():
    clf = TransactionMLClassifier(confidence_threshold=0.42)
    clf.train()

    samples = [
        ("Whole Foods Market Groceries", "Whole Foods", "debit", "categorised", "Food"),
        ("McDonald's Drive Thru Meal", "McDonald's", "debit", "categorised", "Fast Food"),
        ("Uber Airport Ride", "Uber", "debit", "categorised", "Travel"),
        ("Marriott Hotel Stay Weekend", "Marriott", "debit", "categorised", "Hotel"),
        ("Electricity & Power Utility Bill", "City Power", "debit", "categorised", "Bills"),
        ("Venmo Payment to Priya Patel", "Priya Patel", "debit", "categorised", "People"),
        ("Monthly Apartment Rent - Oakwood Residency", "Oakwood", "debit", "categorised", "Rent"),
        ("Monthly Salary Credit", "TechCorp", "credit", "categorised", "Income"),
        ("POS TXN 99482 REF QWERTY", "UNKNOWN", "debit", "uncategorised", None),
        ("ACH DRAFT 7721 UNRECOGNIZED", "UNRECOGNIZED", "debit", "uncategorised", None),
    ]

    for desc, merch, tx_type, expected_group, expected_cat in samples:
        res = clf.predict(description=desc, merchant=merch, amount=50.0, tx_type=tx_type)
        assert res["group_status"] == expected_group, f"Failed group for {desc}: {res}"
        if expected_cat:
            assert res["category"] == expected_cat, f"Failed category for {desc}: {res}"


def test_indian_upi_vendors_classification():
    clf = TransactionMLClassifier(confidence_threshold=0.42)
    clf.train()

    indian_upi_cases = [
        ("UPI-RAJU PAN STALL-raju@ybl", "Raju Pan Stall", "debit", "categorised", "Fast Food"),
        ("GPAY/99123/FAST FOOD CENTER", "Fast Food Center", "debit", "categorised", "Fast Food"),
        ("PHONEPE-RAJ DHABA-rajdhaba@okaxis", "Raj Dhaba", "debit", "categorised", "Food"),
        ("UPI/482910/SHARMA TEA STALL & SAMOSA", "", "debit", "categorised", "Fast Food"),
        ("UPI-APNA DHABA FAMILY RESTAURANT", "Apna Dhaba", "debit", "categorised", "Food"),
        ("UPI-RAMESH KIRANA STORE", "Ramesh Kirana Store", "debit", "categorised", "Groceries"),
        ("BALAJI KIRANA & GENERAL STORE", "Balaji Kirana", "debit", "categorised", "Groceries"),
        ("UPI/BESCOM ELECTRICITY BILL", "BESCOM", "debit", "categorised", "Bills"),
        ("OLA AUTO RIDE KORAMANGALA", "Ola", "debit", "categorised", "Travel"),
        ("OYO ROOMS OVERNIGHT STAY", "OYO", "debit", "categorised", "Hotel"),
        ("GPAY SEND TO SNEHA GUPTA", "Sneha Gupta", "debit", "categorised", "People"),
        ("UPI/482910/House Rent to Owner", "Owner", "debit", "categorised", "Rent"),
        ("UPI PAY 88213 VENDOR X9", "VENDOR X9", "debit", "uncategorised", None),
    ]

    for desc, merch, tx_type, expected_group, expected_cat in indian_upi_cases:
        res = clf.predict(description=desc, merchant=merch, amount=100.0, tx_type=tx_type)
        assert res["group_status"] == expected_group, f"Failed group for {desc}: {res}"
        if expected_cat:
            assert res["category"] == expected_cat, f"Failed category for {desc}: {res}"


def test_brand_names_and_groceries_classification():
    clf = TransactionMLClassifier(confidence_threshold=0.42)
    clf.train()

    brand_cases = [
        ("UPI/FLIPKART PAYMENTS/ORDER 9123", "Flipkart", "Shopping"),
        ("MYNTRA DESIGNS PVT LTD", "Myntra", "Shopping"),
        ("AMAZON PAY INDIA ECOMMERCE", "Amazon", "Shopping"),
        ("BLINKIT GROCERY DELIVERY", "Blinkit", "Groceries"),
        ("ZEPTO INSTANT GROCERY", "Zepto", "Groceries"),
        ("FLIPKART FRESH GROCERY ORDER", "Flipkart Fresh", "Groceries"),
        ("AMAZON FRESH GROCERIES", "Amazon Fresh", "Groceries"),
        ("SWIGGY INSTAMART ORDER", "Swiggy Instamart", "Groceries"),
        ("ZOMATO ONLINE FOOD ORDER", "Zomato", "Food"),
        ("SWIGGY FOOD DELIVERY", "Swiggy", "Food"),
        ("RAPIDO BIKE TAXI RIDE", "Rapido", "Travel"),
        ("UBER INDIA TRIP", "Uber", "Travel"),
        ("OLA CABS RIDE", "Ola", "Travel"),
        ("BHARAT PETROLEUM FUEL STATION", "Bharat Petroleum", "Travel"),
        ("HINDUSTAN PETROLEUM PETROL PUMP", "Hindustan Petroleum", "Travel"),
        ("INDIAN OIL FUEL REFILL", "Indian Oil", "Travel"),
    ]

    for desc, merch, expected_cat in brand_cases:
        res = clf.predict(description=desc, merchant=merch, amount=250.0, tx_type="debit")
        assert res["group_status"] == "categorised", f"Expected categorised for {desc}: {res}"
        assert res["category"] == expected_cat, f"Expected {expected_cat} for {desc}: {res}"


def test_trade_and_entertainment_otts_classification():
    clf = TransactionMLClassifier(confidence_threshold=0.42)
    clf.train()

    cases = [
        ("UPI/GROWW STOCKS & MUTUAL FUNDS", "Groww", "Trade"),
        ("NEXTBILLION TECHNOLOGY GROWW SIP", "Groww", "Trade"),
        ("ZERODHA BROKING KITE FUNDS", "Zerodha", "Trade"),
        ("UPSTOX SECURITIES TRADING", "Upstox", "Trade"),
        ("ANGEL ONE STOCK BROKERAGE", "Angel One", "Trade"),
        ("DHAN EQUITY TRADING", "Dhan", "Trade"),
        ("UPI/DR/509804/KukuFM", "KukuFM", "Entertainment"),
        ("DISNEY HOTSTAR SUBSCRIPTION", "Hotstar", "Entertainment"),
        ("JIOHOTSTAR ANNUAL PLAN", "JioHotstar", "Entertainment"),
        ("ZEE5 PREMIUM OTT PLAN", "Zee5", "Entertainment"),
        ("AMAZON PRIME VIDEO SUBSCRIPTION", "Amazon Prime", "Entertainment"),
        ("PRIME VIDEO MEMBERSHIP", "Prime", "Entertainment"),
        ("NETFLIX INDIA STREAMING", "Netflix", "Entertainment"),
        ("SPOTIFY PREMIUM PLAN", "Spotify", "Entertainment"),
        # Ensure Amazon shopping and Amazon Fresh groceries still classify cleanly
        ("AMAZON PAY INDIA ECOMMERCE", "Amazon", "Shopping"),
        ("AMAZON FRESH GROCERIES", "Amazon Fresh", "Groceries"),
    ]

    for desc, merch, expected_cat in cases:
        res = clf.predict(description=desc, merchant=merch, amount=199.0, tx_type="debit")
        assert res["group_status"] == "categorised", f"Expected categorised for {desc}: {res}"
        assert res["category"] == expected_cat, f"Expected {expected_cat} for {desc}: {res}"


def test_loan_recommendation_logic():
    class DummyUser:
        existing_monthly_emi = 0.0

    # Strong savings -> Eligible
    strong = compute_loan_recommendation(
        user=DummyUser(),
        savings_summary={
            "months_count": 2,
            "monthly_income": 8000.0,
            "monthly_expense": 4000.0,
            "monthly_savings": 4000.0,
            "savings_rate": 50.0,
        },
        ai_score=85,
        category_breakdown=[],
        tenure_months=36,
        annual_interest_rate=10.0,
        desired_loan_amount=30000.0,
    )
    assert strong["can_take_loan"] is True
    assert strong["recommended_loan_amount"] > 30000.0
    assert strong["desired_loan_evaluation"]["verdict"] == "Safe & Affordable"

    # Negative savings -> Not Recommended
    deficit = compute_loan_recommendation(
        user=DummyUser(),
        savings_summary={
            "months_count": 1,
            "monthly_income": 3000.0,
            "monthly_expense": 3400.0,
            "monthly_savings": -400.0,
            "savings_rate": -13.3,
        },
        ai_score=30,
        category_breakdown=[],
    )
    assert deficit["can_take_loan"] is False
    assert deficit["recommended_loan_amount"] == 0.0
    assert deficit["general_repayment_plan"] is not None

    # Risky desired loan -> must include concrete repayment_plan with category limits
    risky = compute_loan_recommendation(
        user=DummyUser(),
        savings_summary={
            "months_count": 2,
            "monthly_income": 45000.0,
            "monthly_expense": 35000.0,
            "monthly_savings": 10000.0,
            "savings_rate": 22.2,
        },
        ai_score=72,
        category_breakdown=[
            {"category": "Rent", "amount": 19000.0, "is_essential": True, "color": "#6366f1"},
            {"category": "Shopping", "amount": 16000.0, "is_essential": False, "color": "#eab308"},
            {"category": "Fast Food", "amount": 8000.0, "is_essential": False, "color": "#f97316"},
            {"category": "Food", "amount": 14000.0, "is_essential": True, "color": "#10b981"},
        ],
        tenure_months=24,
        annual_interest_rate=10.5,
        desired_loan_amount=220000.0,
    )
    eval_obj = risky["desired_loan_evaluation"]
    assert eval_obj["verdict"] == "Too Risky"
    plan = eval_obj["repayment_plan"]
    assert plan is not None
    assert plan["extra_savings_needed"] > 0
    assert plan["total_planned_monthly_saved"] > 0
    limited_cats = {lim["category"] for lim in plan["expense_limits"]}
    assert "Shopping" in limited_cats
    assert "Fast Food" in limited_cats
    assert "Rent" not in limited_cats

    # Custom desired savings while loan: met without cuts when net_free_savings >= req_emi + desired_savings
    met_goal = compute_loan_recommendation(
        user=DummyUser(),
        savings_summary={
            "months_count": 2,
            "monthly_income": 45000.0,
            "monthly_expense": 35000.0,
            "monthly_savings": 10000.0,
            "savings_rate": 22.2,
        },
        ai_score=72,
        category_breakdown=[
            {"category": "Rent", "amount": 19000.0, "is_essential": True, "color": "#6366f1"},
            {"category": "Shopping", "amount": 16000.0, "is_essential": False, "color": "#eab308"},
            {"category": "Fast Food", "amount": 8000.0, "is_essential": False, "color": "#f97316"},
            {"category": "Food", "amount": 14000.0, "is_essential": True, "color": "#10b981"},
        ],
        tenure_months=36,
        annual_interest_rate=10.5,
        desired_loan_amount=200000.0,
        desired_savings_while_loan=2000.0,
        currency="₹",
    )
    cap_met = met_goal["custom_savings_capacity"]
    assert cap_met is not None
    assert cap_met["desired_savings_while_loan"] == 2000.0
    assert cap_met["available_emi"] == 8000.0
    assert cap_met["affordable_loan_amount"] > 200000.0
    eval_met = met_goal["desired_loan_evaluation"]
    assert eval_met["verdict"] == "Meets Your Savings Goal"
    assert eval_met["repayment_plan"] is None
    assert "₹" in eval_met["note"]

    # Custom desired savings while loan: shortfall triggers repayment_plan targeting req_emi + desired_savings
    short_goal = compute_loan_recommendation(
        user=DummyUser(),
        savings_summary={
            "months_count": 2,
            "monthly_income": 45000.0,
            "monthly_expense": 35000.0,
            "monthly_savings": 10000.0,
            "savings_rate": 22.2,
        },
        ai_score=72,
        category_breakdown=[
            {"category": "Rent", "amount": 19000.0, "is_essential": True, "color": "#6366f1"},
            {"category": "Shopping", "amount": 16000.0, "is_essential": False, "color": "#eab308"},
            {"category": "Fast Food", "amount": 8000.0, "is_essential": False, "color": "#f97316"},
            {"category": "Food", "amount": 14000.0, "is_essential": True, "color": "#10b981"},
        ],
        tenure_months=36,
        annual_interest_rate=10.5,
        desired_loan_amount=200000.0,
        desired_savings_while_loan=5000.0,
        currency="₹",
    )
    cap_short = short_goal["custom_savings_capacity"]
    assert cap_short is not None
    assert cap_short["available_emi"] == 5000.0
    eval_short = short_goal["desired_loan_evaluation"]
    assert eval_short["verdict"] == "Short of Your Savings Goal"
    short_plan = eval_short["repayment_plan"]
    assert short_plan is not None
    assert short_plan["desired_savings_while_loan"] == 5000.0
    assert short_plan["target_monthly_savings"] == round(eval_short["estimated_emi"] + 5000.0, 2)
    assert short_plan["extra_savings_needed"] > 0
    assert "₹" in eval_short["note"]

