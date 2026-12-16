import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_score
from sklearn.pipeline import FeatureUnion, Pipeline

from .database import BASE_DIR, DATA_DIR, Category, MLModelMetadata, Transaction

MODEL_PATH = DATA_DIR / "transaction_classifier.joblib"
CURRENT_MODEL_VERSION = "v1.1.1"

# Generic payment-rail tokens that should NOT count as category-vocabulary overlap
RAIL_NOISE_TOKENS = {
    "upi",
    "pay",
    "gpay",
    "phonepe",
    "paytm",
    "bhim",
    "pos",
    "txn",
    "ref",
    "card",
    "debit",
    "credit",
    "payment",
    "transfer",
    "imps",
    "neft",
    "rtgs",
    "store",
    "shop",
    "center",
    "centre",
}

# Rich curated seed dataset covering Food, Travel, Hotel, Fast Food, Bills, People, Rent, etc.
# Includes international + Indian UPI payment vendors & street/local merchants.
BASE_TRAINING_DATA: List[Tuple[str, str]] = [
    # Food (Groceries, Dining, Dhabas, Tiffin, Kirana, Coffee, Bakery)
    ("Whole Foods Market Groceries", "Food"),
    ("Trader Joe's Organic Food", "Food"),
    ("Fresh Mart Supermarket Groceries", "Food"),
    ("Olive Garden Dinner", "Food"),
    ("Starbucks Coffee & Croissant", "Food"),
    ("Local Bakery Fresh Bread", "Food"),
    ("Aldi Supermarket Produce", "Food"),
    ("Kroger Grocery Store", "Food"),
    ("Costco Wholesale Groceries", "Food"),
    ("Italian Bistro Family Dinner", "Food"),
    ("Organic Farmers Market", "Food"),
    ("Sprouts Farmers Market Vegetables", "Food"),
    ("Panera Bread Soup & Salad", "Food"),
    ("Cafe Latte Breakfast Spot", "Food"),
    ("Seafood Grill Restaurant", "Food"),
    ("BigBasket Grocery Delivery", "Food"),
    ("Milk Dairy & Fruits Mart", "Food"),
    ("Fine Dining Steakhouse", "Food"),
    ("Asian Kitchen Sushi Bar", "Food"),
    ("Tea House & Bakery", "Food"),
    ("Safeway Food & Produce", "Food"),
    ("Supermarket Weekly Ration", "Food"),
    ("Raj Dhaba", "Food"),
    ("Sharma Dhaba Highway Meal", "Food"),
    ("Apna Dhaba Family Restaurant", "Food"),
    ("Punjabi Dhaba Dinner", "Food"),
    ("Udupi Darshini Tiffin", "Food"),
    ("Saravana Bhavan South Indian", "Food"),
    ("Bikanervala Sweets & Thali", "Food"),
    ("Haldiram Restaurant Meal", "Food"),
    ("Annapurna Mess & Tiffin", "Food"),
    ("Ramesh Kirana Store", "Food"),
    ("Balaji Kirana & General Store", "Food"),
    ("DMart Supermarket Groceries", "Food"),
    ("Reliance Fresh Vegetables", "Food"),
    ("Blinkit Instant Grocery", "Food"),
    ("Zepto Grocery Delivery", "Food"),
    ("Swiggy Instamart Groceries", "Food"),
    ("Mother Dairy Milk & Curd", "Food"),
    ("Gupta Sweets & Bakery", "Food"),
    ("Biryani House Meal", "Food"),
    ("Monthly Tiffin & Mess Service", "Food"),
    ("Amul Parlour Dairy", "Food"),
    ("College Canteen Lunch", "Food"),
    ("Local Grocery Store", "Food"),

    # Fast Food (International QSR + Indian Street Food, Pan Stalls, Fast Food Centers, Chai Tapri)
    ("McDonald's Drive Thru Meal", "Fast Food"),
    ("KFC Crispy Bucket Combo", "Fast Food"),
    ("Domino's Pizza Delivery", "Fast Food"),
    ("Burger King Whopper Combo", "Fast Food"),
    ("Subway 6inch Meal", "Fast Food"),
    ("Chipotle Mexican Grill Bowl", "Fast Food"),
    ("Taco Bell Crunchwrap Box", "Fast Food"),
    ("Pizza Hut Pepperoni Slice", "Fast Food"),
    ("Wendy's Baconator Combo", "Fast Food"),
    ("Chick-fil-A Chicken Sandwich", "Fast Food"),
    ("Popeyes Fried Chicken", "Fast Food"),
    ("Five Guys Burgers and Fries", "Fast Food"),
    ("Dunkin Donuts Quick Bite", "Fast Food"),
    ("Papa Johns Pizza Order", "Fast Food"),
    ("Shake Shack Burger Fries", "Fast Food"),
    ("Quick Bite Hotdog Stand", "Fast Food"),
    ("Panda Express Takeout", "Fast Food"),
    ("Sonic Drive-In Shake", "Fast Food"),
    ("Little Caesars Pizza", "Fast Food"),
    ("Jack in the Box Tacos", "Fast Food"),
    ("Raju Pan Stall", "Fast Food"),
    ("Shankar Paan Stall", "Fast Food"),
    ("Gupta Pan Shop", "Fast Food"),
    ("Mahadev Paan Bhandar", "Fast Food"),
    ("Fast Food Center", "Fast Food"),
    ("Sharma Fast Food Center", "Fast Food"),
    ("Bittu Fast Food Corner", "Fast Food"),
    ("Chinese Fast Food Van", "Fast Food"),
    ("Chowmein & Momos Stall", "Fast Food"),
    ("Chai Tapri & Samosa", "Fast Food"),
    ("Sharma Tea Stall", "Fast Food"),
    ("Samosa & Kachori Corner", "Fast Food"),
    ("Vada Pav Street Stall", "Fast Food"),
    ("Pani Puri & Chaat Bhandar", "Fast Food"),
    ("Bhel Puri & Chaat Stall", "Fast Food"),
    ("Momos & Rolls Center", "Fast Food"),
    ("Kathi Roll Express", "Fast Food"),
    ("Shawarma King Corner", "Fast Food"),
    ("Zomato Fast Food Order", "Fast Food"),
    ("Swiggy Quick Bites", "Fast Food"),
    ("Pav Bhaji Center", "Fast Food"),
    ("Pakora & Chai Stall", "Fast Food"),
    ("Maggi Point Canteen", "Fast Food"),

    # Travel
    ("Uber Airport Ride", "Travel"),
    ("Lyft Ride Downtown", "Travel"),
    ("Delta Airlines Flight Ticket", "Travel"),
    ("Metro Rail Monthly Pass", "Travel"),
    ("Train Ticket Amtrak Express", "Travel"),
    ("United Airlines Airfare", "Travel"),
    ("Ola Cab City Commute", "Travel"),
    ("Shell Gas Station Fuel", "Travel"),
    ("Chevron Petrol Pump Refill", "Travel"),
    ("Highway Toll Booth Charge", "Travel"),
    ("City Airport Parking Fee", "Travel"),
    ("Greyhound Bus Ticket", "Travel"),
    ("Southwest Airlines Boarding", "Travel"),
    ("American Airlines Flight Booking", "Travel"),
    ("Subway Metro Transit Card", "Travel"),
    ("Yellow Cab Taxi Ride", "Travel"),
    ("Exxon Mobil Fuel Stop", "Travel"),
    ("Indigo Airlines Flight", "Travel"),
    ("Railway Reservation Ticket", "Travel"),
    ("Car Rental Hertz Trip", "Travel"),
    ("Rapido Bike Taxi Ride", "Travel"),
    ("Namma Yatri Auto Fare", "Travel"),
    ("Ola Auto Rickshaw", "Travel"),
    ("IRCTC Train Ticket Booking", "Travel"),
    ("RedBus Intercity Bus Ticket", "Travel"),
    ("Delhi Metro DMRC Card Recharge", "Travel"),
    ("FASTag Highway Toll Recharge", "Travel"),
    ("Indian Oil Petrol Pump", "Travel"),
    ("HPCL Petrol Station Fuel", "Travel"),
    ("Bharat Petroleum Diesel", "Travel"),
    ("Air India Flight Ticket", "Travel"),
    ("Vistara Airlines Booking", "Travel"),

    # Hotel
    ("Marriott Hotel Stay Weekend", "Hotel"),
    ("Hilton Garden Inn Booking", "Hotel"),
    ("Hyatt Regency Room Charge", "Hotel"),
    ("Airbnb Vacation Stay", "Hotel"),
    ("Holiday Inn Express Checkin", "Hotel"),
    ("Sheraton Resort Accommodation", "Hotel"),
    ("Four Seasons Hotel Suite", "Hotel"),
    ("Best Western Motel Room", "Hotel"),
    ("Radisson Blu Hotel Stay", "Hotel"),
    ("Taj Palace Hotel Booking", "Hotel"),
    ("Oyo Rooms Overnight Stay", "Hotel"),
    ("Westin Hotel Conference Stay", "Hotel"),
    ("Boutique Lodge & Spa", "Hotel"),
    ("Booking.com Hotel Reservation", "Hotel"),
    ("Expedia Resort Room", "Hotel"),
    ("InterContinental Hotel Night", "Hotel"),
    ("Courtyard by Marriott Stay", "Hotel"),
    ("Hampton Inn Room Bill", "Hotel"),
    ("Motel 6 Lodging Charge", "Hotel"),
    ("Ritz Carlton Hospitality", "Hotel"),
    ("Treebo Trend Hotel Stay", "Hotel"),
    ("FabHotel Room Booking", "Hotel"),
    ("Lemon Tree Hotel Stay", "Hotel"),
    ("Ginger Hotel Accommodation", "Hotel"),
    ("Zostel Hostel Room", "Hotel"),
    ("Yatri Niwas Lodge Stay", "Hotel"),
    ("MakeMyTrip Hotel Booking", "Hotel"),
    ("Goibibo Resort Stay", "Hotel"),

    # Bills
    ("Electricity & Power Utility Bill", "Bills"),
    ("Fiber Internet & Mobile Bill", "Bills"),
    ("Water & Gas Municipal Bill", "Bills"),
    ("Broadband & Electricity Bill", "Bills"),
    ("Netflix & Cloud Storage Bill", "Bills"),
    ("Verizon Wireless Phone Bill", "Bills"),
    ("AT&T Fiber Internet Monthly", "Bills"),
    ("City Power Electric Utility", "Bills"),
    ("Municipal Water Supply Bill", "Bills"),
    ("Natural Gas Heating Utility", "Bills"),
    ("T-Mobile Postpaid Plan", "Bills"),
    ("Comcast Xfinity Cable Bill", "Bills"),
    ("Spotify Premium Subscription", "Bills"),
    ("Health Insurance Monthly Premium", "Bills"),
    ("Car Insurance Auto Policy", "Bills"),
    ("Trash & Sewage Utility Fee", "Bills"),
    ("Prepaid Mobile Recharge", "Bills"),
    ("Apple iCloud Subscription", "Bills"),
    ("Broadband Wifi Renewal", "Bills"),
    ("Electricity Board Payment", "Bills"),
    ("BESCOM Electricity Bill", "Bills"),
    ("Tata Power Utility Bill", "Bills"),
    ("MSEDCL Mahavitaran Bill", "Bills"),
    ("BSES Electricity Payment", "Bills"),
    ("Jio Fiber Broadband Recharge", "Bills"),
    ("Airtel Postpaid & WiFi Bill", "Bills"),
    ("Vi Mobile Prepaid Recharge", "Bills"),
    ("ACT Fibernet Internet Bill", "Bills"),
    ("Indane Gas Cylinder Booking", "Bills"),
    ("HP Gas Refill Payment", "Bills"),
    ("Bharat Gas Cylinder Bill", "Bills"),
    ("Tata Play DTH Recharge", "Bills"),
    ("Disney Hotstar Subscription", "Bills"),

    # People
    ("Transfer to Rahul Sharma", "People"),
    ("Venmo Payment to Priya Patel", "People"),
    ("Zelle Transfer to Mom", "People"),
    ("Send Money to Alex Mercer", "People"),
    ("UPI Transfer to Friend Aman", "People"),
    ("PayPal Send to John Doe", "People"),
    ("Split Dinner with Sarah", "People"),
    ("Reimbursement to Roommate", "People"),
    ("Cash App Transfer to David", "People"),
    ("Family Support to Dad", "People"),
    ("Birthday Gift Transfer to Sister", "People"),
    ("Peer to Peer Payment Mike", "People"),
    ("Repay Friend Loan Emily", "People"),
    ("NEFT Transfer to Cousin", "People"),
    ("IMPS Send to Colleague", "People"),
    ("Shared Trip Split to Kevin", "People"),
    ("Zelle Sent to Landlord Brother", "People"),
    ("Venmo Sent to Jessica", "People"),
    ("Transfer Money to Wife", "People"),
    ("Gift Cash to Nephew", "People"),
    ("UPI Payment to Rohit Kumar", "People"),
    ("GPay Send to Sneha Gupta", "People"),
    ("PhonePe Transfer to Amit Verma", "People"),
    ("Paytm Send to Vikas Singh", "People"),
    ("BHIM UPI Paid to Ankit", "People"),
    ("UPI Sent to Suresh Yadav", "People"),
    ("Money Transfer to Pooja", "People"),
    ("GPay Paid to Deepak", "People"),

    # Rent
    ("Monthly Apartment Rent - Oakwood Residency", "Rent"),
    ("House Rent Monthly Lease", "Rent"),
    ("Apartment Lease Payment", "Rent"),
    ("Monthly Flat Rent Transfer", "Rent"),
    ("Studio Rent Payment", "Rent"),
    ("Condo Association & Rent", "Rent"),
    ("PG Accommodation Monthly Rent", "Rent"),
    ("Housing Society Rent Charge", "Rent"),
    ("Residential Property Rent", "Rent"),
    ("Room Rent Monthly Due", "Rent"),
    ("Townhouse Lease Installment", "Rent"),
    ("Landlord Monthly House Rent", "Rent"),
    ("Duplex Apartment Rent", "Rent"),
    ("Dormitory Housing Rent", "Rent"),
    ("Villa Rental Monthly Fee", "Rent"),
    ("Tenant Monthly Rent Check", "Rent"),
    ("Security Deposit & First Rent", "Rent"),
    ("Avalon Apartments Rent", "Rent"),
    ("NoBroker House Rent Pay", "Rent"),
    ("PG Hostel Monthly Rent UPI", "Rent"),
    ("Society Maintenance & Flat Rent", "Rent"),

    # Shopping
    ("Amazon Marketplace Order", "Shopping"),
    ("Walmart Department Store", "Shopping"),
    ("Target Retail Purchase", "Shopping"),
    ("Apple Store Electronics", "Shopping"),
    ("Nike Sportswear Shoes", "Shopping"),
    ("Zara Clothing & Apparel", "Shopping"),
    ("Flipkart Online Shopping", "Shopping"),
    ("Best Buy Gadgets Purchase", "Shopping"),
    ("IKEA Home Furniture", "Shopping"),
    ("H&M Fashion Mall", "Shopping"),
    ("Home Depot Hardware Store", "Shopping"),
    ("Macy's Department Store", "Shopping"),
    ("Myntra Fashion Clothing", "Shopping"),
    ("Ajio Apparel Order", "Shopping"),
    ("Meesho Shopping Order", "Shopping"),
    ("Croma Electronics Store", "Shopping"),
    ("Reliance Digital Gadgets", "Shopping"),
    ("Nykaa Cosmetics Order", "Shopping"),
    ("Decathlon Sports Equipment", "Shopping"),

    # Healthcare
    ("CVS Pharmacy Medicine", "Healthcare"),
    ("Walgreens Prescription Drug", "Healthcare"),
    ("City Hospital Clinic Visit", "Healthcare"),
    ("Dental Care Checkup Fee", "Healthcare"),
    ("Diagnostic Lab Blood Test", "Healthcare"),
    ("Optometrist Eye Exam", "Healthcare"),
    ("Apollo Pharmacy Tablets", "Healthcare"),
    ("Urgent Care Medical Bill", "Healthcare"),
    ("Dr Smith Consultation Fee", "Healthcare"),
    ("Physical Therapy Session", "Healthcare"),
    ("MedPlus Pharmacy Store", "Healthcare"),
    ("PharmEasy Medicine Order", "Healthcare"),
    ("Tata 1mg Pharmacy Bill", "Healthcare"),
    ("Netmeds Online Chemist", "Healthcare"),
    ("Practo Doctor Appointment", "Healthcare"),
    ("Dr Lal PathLabs Test", "Healthcare"),
    ("Local Medical Chemist Shop", "Healthcare"),

    # Entertainment
    ("AMC Movie Theater Tickets", "Entertainment"),
    ("Cineplex IMAX Cinema", "Entertainment"),
    ("Steam Video Game Store", "Entertainment"),
    ("PlayStation Network Game", "Entertainment"),
    ("Live Music Concert Ticket", "Entertainment"),
    ("Theme Park Admission", "Entertainment"),
    ("Bowling Alley Night Out", "Entertainment"),
    ("BookMyShow Movie Booking", "Entertainment"),
    ("Museum Entry Ticket", "Entertainment"),
    ("Golf Club Weekend Pass", "Entertainment"),
    ("PVR Cinemas Movie Tickets", "Entertainment"),
    ("INOX Multiplex Cinema", "Entertainment"),
    ("Wonderla Amusement Park", "Entertainment"),

    # Income
    ("Monthly Salary Credit", "Income"),
    ("Payroll Direct Deposit", "Income"),
    ("Freelance Consulting Payout", "Income"),
    ("Client Invoice Payment Received", "Income"),
    ("Quarterly Bonus Credit", "Income"),
    ("Stock Dividend Payout", "Income"),
    ("Bank Savings Interest Credited", "Income"),
    ("Tax Refund Deposit", "Income"),
    ("Side Project Revenue Payout", "Income"),
    ("Salary Stipend Transfer", "Income"),
    ("Salary Credit NEFT", "Income"),
    ("Freelance UPI Payment Received", "Income"),
    ("Cashback & Refund Credited", "Income"),
    ("Office Travel Reimbursement", "Income"),
]

# Keywords that clearly signal opaque/unrecognized bank codes when no category token matches
UNKNOWN_NOISE_PATTERNS = re.compile(
    r"\b(unknown|unrecognized|mystery|misc|pos txn|card auth|ach draft|ref \d+|vendor x|txn \d+)\b",
    re.IGNORECASE,
)


VENDOR_NOISE_WORDS = RAIL_NOISE_TOKENS | {
    "ach",
    "draft",
    "misc",
    "auth",
    "via",
    "to",
    "from",
    "paid",
    "sent",
    "money",
    "unknown",
    "unrecognized",
    "na",
    "none",
    "sbin",
    "hdfc",
    "icici",
    "utib",
    "kkbk",
}


def clean_vendor_text(text: str) -> str:
    """Strip UPI handles, numeric refs, and payment-rail tokens to isolate vendor name."""
    if not text:
        return ""
    s = re.sub(r"@[a-zA-Z0-9._-]+", " ", text)
    s = re.sub(r"\b\d{4,}\b", " ", s)
    s = re.sub(
        r"\b(paytmqr|bharatpe|okicici|okaxis|oksbi|okhdfcbank)\w*\b",
        " ",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"[^a-zA-Z0-9\s']", " ", s)
    tokens = [
        tok
        for tok in s.lower().split()
        if tok not in VENDOR_NOISE_WORDS and not tok.isdigit()
    ]
    return " ".join(tokens).strip()


def extract_vendor_signatures(description: str, merchant: str = "") -> List[str]:
    """Return ordered list of distinctive normalized vendor signatures for matching related txs."""
    sigs: List[str] = []
    m_clean = clean_vendor_text(merchant)
    d_clean = clean_vendor_text(description)
    for cand in (m_clean, d_clean):
        if cand and len(cand) >= 4 and cand not in sigs:
            sigs.append(cand)
    return sigs


def match_vendor_rule(
    description: str,
    merchant: str,
    compiled_rules: List[Tuple[str, Optional[re.Pattern], str]],
) -> Optional[str]:
    """Check if (description, merchant) matches any learned vendor rule."""
    if not compiled_rules:
        return None
    d_clean = clean_vendor_text(description)
    m_clean = clean_vendor_text(merchant)
    for sig, pattern, category in compiled_rules:
        if sig == d_clean or (m_clean and sig == m_clean):
            return category
        if pattern is not None:
            if pattern.search(d_clean) or (m_clean and pattern.search(m_clean)):
                return category
    return None


def compile_vendor_rules(
    rules: List[Tuple[str, str]],
) -> List[Tuple[str, Optional[re.Pattern], str]]:
    """Compile (vendor_signature, category) pairs into fast matchers (longest first)."""
    sorted_rules = sorted(rules, key=lambda r: len(r[0]), reverse=True)
    compiled: List[Tuple[str, Optional[re.Pattern], str]] = []
    for sig, category in sorted_rules:
        sig_clean = sig.strip().lower()
        if not sig_clean:
            continue
        # Allow whole-phrase boundary matching for multi-word or distinctive (>=5 char) signatures
        pattern = (
            re.compile(rf"\b{re.escape(sig_clean)}\b")
            if (" " in sig_clean or len(sig_clean) >= 5)
            else None
        )
        compiled.append((sig_clean, pattern, category))
    return compiled


def _normalize_text(description: str, merchant: str = "", tx_type: str = "debit") -> str:
    combined = f"{description or ''} {merchant or ''}".strip()
    # Strip UPI VPA handles (e.g. @okicici, @ybl, @okaxis, @paytm)
    combined = re.sub(r"@[a-zA-Z0-9._-]+", " ", combined)
    # Strip long transaction reference IDs (4+ digits) & UPI banking prefixes
    combined = re.sub(r"\b\d{4,}\b", " ", combined)
    combined = re.sub(r"\b(paytmqr|bharatpe|okicici|okaxis|oksbi|okhdfcbank)\w*\b", " ", combined, flags=re.IGNORECASE)
    # Split hyphens, slashes, dots, underscores into spaces so UPI-RAJU-PAN-STALL tokenizes cleanly
    combined = re.sub(r"[^a-zA-Z0-9\s']", " ", combined)
    combined = re.sub(r"\s+", " ", combined).strip().lower()
    if tx_type and tx_type.lower() == "credit":
        combined = f"{combined} credit_tx"
    return combined


def _build_pipeline() -> Pipeline:
    features = FeatureUnion(
        [
            (
                "word_tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=1,
                    sublinear_tf=True,
                    stop_words="english",
                ),
            ),
            (
                "char_tfidf",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=1,
                    sublinear_tf=True,
                ),
            ),
        ]
    )
    clf = LogisticRegression(
        C=3.5,
        max_iter=1000,
        class_weight="balanced",
        random_state=42,
    )
    return Pipeline([("features", features), ("clf", clf)])


class TransactionMLClassifier:
    """Scikit-learn TF-IDF + LogisticRegression transaction classifier with confidence gating."""

    def __init__(self, confidence_threshold: float = 0.42):
        self.confidence_threshold = confidence_threshold
        self.pipeline: Optional[Pipeline] = None
        self.classes_: List[str] = []
        self.accuracy: float = 0.0
        self.training_samples: int = 0
        self.user_feedback_samples: int = 0
        self.version: str = "v1.0.0"
        self.known_vocab: set[str] = set()

    def _collect_training_corpus(
        self,
        db_categories: Optional[List[Category]] = None,
        feedback_transactions: Optional[List[Transaction]] = None,
    ) -> Tuple[List[str], List[str], List[float], int]:
        texts: List[str] = []
        labels: List[str] = []
        weights: List[float] = []

        for text, label in BASE_TRAINING_DATA:
            tx_type = "credit" if label == "Income" else "debit"
            texts.append(_normalize_text(text, "", tx_type))
            labels.append(label)
            weights.append(1.0)

        # Incorporate Admin-configured category keywords so new categories/keywords work immediately
        if db_categories:
            for cat in db_categories:
                kw_list = [k.strip() for k in (cat.keywords or "").split(",") if k.strip()]
                for kw in kw_list:
                    tx_type = "credit" if cat.name.lower() == "income" else "debit"
                    texts.append(_normalize_text(f"{cat.name} {kw}", kw, tx_type))
                    labels.append(cat.name)
                    weights.append(1.5)
                if cat.description:
                    tx_type = "credit" if cat.name.lower() == "income" else "debit"
                    texts.append(_normalize_text(f"{cat.name} {cat.description}", "", tx_type))
                    labels.append(cat.name)
                    weights.append(1.0)

        feedback_count = 0
        seen_feedback = set()
        if feedback_transactions:
            for tx in feedback_transactions:
                if tx.category and tx.classification_source in ("user_classified", "admin_rule", "user_rule"):
                    norm = _normalize_text(tx.description, tx.merchant, tx.tx_type)
                    key = (norm, tx.category)
                    if key not in seen_feedback:
                        seen_feedback.add(key)
                        texts.append(norm)
                        labels.append(tx.category)
                        weights.append(2.5)
                        feedback_count += 1

        return texts, labels, weights, feedback_count

    def train(
        self,
        db_categories: Optional[List[Category]] = None,
        feedback_transactions: Optional[List[Transaction]] = None,
        version: Optional[str] = None,
        compute_cv: bool = True,
    ) -> Dict:
        texts, labels, weights, feedback_count = self._collect_training_corpus(
            db_categories, feedback_transactions
        )
        pipeline = _build_pipeline()
        pipeline.fit(texts, labels, clf__sample_weight=np.array(weights))

        if compute_cv:
            cv_folds = min(5, max(2, min(labels.count(c) for c in set(labels))))
            try:
                scores = cross_val_score(_build_pipeline(), texts, labels, cv=cv_folds)
                accuracy = float(np.mean(scores))
            except Exception:
                accuracy = float(pipeline.score(texts, labels))
        else:
            accuracy = self.accuracy or float(pipeline.score(texts, labels))

        self.pipeline = pipeline
        self.classes_ = list(pipeline.classes_)
        self.accuracy = round(accuracy, 4)
        self.training_samples = len(texts)
        self.user_feedback_samples = feedback_count
        if version:
            self.version = version

        # Build meaningful known non-numeric tokens for out-of-distribution detection
        vocab = set()
        for t in texts:
            for tok in t.split():
                if (
                    len(tok) >= 3
                    and not tok.isdigit()
                    and tok != "credit_tx"
                    and tok not in RAIL_NOISE_TOKENS
                ):
                    vocab.add(tok)
        self.known_vocab = vocab

        self.save()
        return self.get_info()

    def save(self) -> None:
        MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "pipeline": self.pipeline,
            "classes_": self.classes_,
            "accuracy": self.accuracy,
            "training_samples": self.training_samples,
            "user_feedback_samples": self.user_feedback_samples,
            "confidence_threshold": self.confidence_threshold,
            "version": self.version,
            "known_vocab": self.known_vocab,
        }
        joblib.dump(payload, MODEL_PATH)

    def load_cached(self) -> Optional[Dict]:
        if MODEL_PATH.exists():
            try:
                payload = joblib.load(MODEL_PATH)
                loaded_ver = payload.get("version", "v1.0.0")
                if loaded_ver >= CURRENT_MODEL_VERSION:
                    self.pipeline = payload["pipeline"]
                    self.classes_ = payload["classes_"]
                    self.accuracy = payload["accuracy"]
                    self.training_samples = payload["training_samples"]
                    self.user_feedback_samples = payload.get("user_feedback_samples", 0)
                    self.confidence_threshold = payload.get("confidence_threshold", 0.42)
                    self.version = loaded_ver
                    self.known_vocab = payload.get("known_vocab", set())
                    return self.get_info()
            except Exception:
                pass
        return None

    def load_or_train(
        self,
        db_categories: Optional[List[Category]] = None,
        feedback_transactions: Optional[List[Transaction]] = None,
    ) -> Dict:
        cached = self.load_cached()
        if cached is not None:
            return cached
        return self.train(db_categories, feedback_transactions, version=CURRENT_MODEL_VERSION)

    def get_info(self) -> Dict:
        return {
            "version": self.version,
            "accuracy": self.accuracy,
            "training_samples": self.training_samples,
            "user_feedback_samples": self.user_feedback_samples,
            "confidence_threshold": self.confidence_threshold,
            "categories": self.classes_,
        }

    def predict_batch(
        self,
        items: List[Tuple[str, str, str]],
    ) -> List[Dict]:
        """Vectorized batch prediction with deduplication for high-volume (50K+) uploads."""
        if not items:
            return []
        if self.pipeline is None:
            self.load_or_train()

        # Deduplicate exact (description, merchant, tx_type) triples
        unique_keys: List[Tuple[str, str, str]] = []
        key_to_idx: Dict[Tuple[str, str, str], int] = {}
        item_indices: List[int] = []

        for desc, merch, tx_type in items:
            k = (desc or "", merch or "", (tx_type or "debit").lower())
            idx = key_to_idx.get(k)
            if idx is None:
                idx = len(unique_keys)
                key_to_idx[k] = idx
                unique_keys.append(k)
            item_indices.append(idx)

        norm_texts = [_normalize_text(d, m, t) for d, m, t in unique_keys]

        # Run vectorized TF-IDF + LogisticRegression predict_proba in chunks
        chunk_size = 10000
        proba_chunks = []
        for start in range(0, len(norm_texts), chunk_size):
            proba_chunks.append(
                self.pipeline.predict_proba(norm_texts[start : start + chunk_size])
            )
        proba_matrix = np.vstack(proba_chunks)

        best_indices = np.argmax(proba_matrix, axis=1)
        income_col = (
            self.classes_.index("Income") if "Income" in self.classes_ else None
        )
        known_vocab = self.known_vocab
        threshold = self.confidence_threshold

        unique_results: List[Dict] = []
        for row_i, (desc, merch, tx_type) in enumerate(unique_keys):
            norm_text = norm_texts[row_i]
            has_overlap = False
            for tok in norm_text.split():
                if (
                    len(tok) >= 3
                    and not tok.isdigit()
                    and tok != "credit_tx"
                    and tok not in RAIL_NOISE_TOKENS
                    and tok in known_vocab
                ):
                    has_overlap = True
                    break

            proba = proba_matrix[row_i]
            best_idx = int(best_indices[row_i])
            best_label = self.classes_[best_idx]
            best_conf = float(proba[best_idx])

            if not has_overlap:
                if UNKNOWN_NOISE_PATTERNS.search(f"{desc} {merch}"):
                    effective_conf = min(best_conf, 0.28)
                elif best_conf < 0.65:
                    effective_conf = best_conf * 0.72
                else:
                    effective_conf = best_conf
            else:
                effective_conf = best_conf

            effective_conf = round(max(0.0, min(1.0, effective_conf)), 4)

            if (
                tx_type == "debit"
                and best_label == "Income"
                and effective_conf < 0.75
                and income_col is not None
            ):
                # Pick highest-probability non-Income category
                masked = proba.copy()
                masked[income_col] = -1.0
                alt_idx = int(np.argmax(masked))
                best_label = self.classes_[alt_idx]
                effective_conf = round(
                    float(proba[alt_idx]) * (1.0 if has_overlap else 0.72), 4
                )

            is_categorised = effective_conf >= threshold
            unique_results.append(
                {
                    "group_status": "categorised" if is_categorised else "uncategorised",
                    "predicted_category": best_label,
                    "category": best_label if is_categorised else None,
                    "confidence": effective_conf,
                }
            )

        return [unique_results[i] for i in item_indices]

    def predict(
        self,
        description: str,
        merchant: str = "",
        amount: float = 0.0,
        tx_type: str = "debit",
    ) -> Dict:
        return self.predict_batch([(description, merchant, tx_type)])[0]


classifier = TransactionMLClassifier()


def sync_model_metadata(db, info: Dict) -> MLModelMetadata:
    meta = MLModelMetadata(
        version=info["version"],
        accuracy=info["accuracy"],
        training_samples=info["training_samples"],
        user_feedback_samples=info["user_feedback_samples"],
        confidence_threshold=info["confidence_threshold"],
        categories_json=json.dumps(info["categories"]),
        trained_at=datetime.now(timezone.utc),
    )
    db.add(meta)
    db.commit()
    db.refresh(meta)
    return meta
