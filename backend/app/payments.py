import hashlib
import hmac
import os
import re
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode

import httpx

RAZORPAY_API_BASE = "https://api.razorpay.com/v1"
UPI_ID_RE = re.compile(r"^[a-zA-Z0-9._-]{2,64}@[a-zA-Z0-9.-]{2,32}$")

# Platform-owned UPI receiver & Razorpay credentials (set via server config/env, never asked from end-users)
DEFAULT_MERCHANT_UPI_ID = "9046758890@apl"
DEFAULT_MERCHANT_UPI_NAME = "Finco Savings"


def get_platform_upi_config() -> Tuple[str, str]:
    upi_id = (os.environ.get("FINCO_UPI_ID") or DEFAULT_MERCHANT_UPI_ID or "").strip()
    upi_name = (
        os.environ.get("FINCO_UPI_NAME") or DEFAULT_MERCHANT_UPI_NAME or "Finco Savings Vault"
    ).strip()
    return upi_id, upi_name


def get_razorpay_credentials(
    override_key_id: Optional[str] = None,
    override_key_secret: Optional[str] = None,
) -> Tuple[str, str, str]:
    """Resolve Razorpay (key_id, key_secret, webhook_secret) cleanly."""
    key_id = (override_key_id or os.environ.get("RAZORPAY_KEY_ID") or "").strip()
    key_secret = (override_key_secret or os.environ.get("RAZORPAY_KEY_SECRET") or "").strip()
    webhook_secret = (os.environ.get("RAZORPAY_WEBHOOK_SECRET") or key_secret).strip()
    return key_id, key_secret, webhook_secret


def razorpay_mode_label(key_id: str) -> str:
    if not key_id:
        return "unconfigured"
    if key_id.startswith("rzp_live_"):
        return "live"
    return "test"


def build_upi_payment_uri(
    upi_id: str,
    payee_name: str,
    amount: float,
    note: str = "Finco Goal Savings",
) -> str:
    """Build an NPCI-compliant upi://pay deep link for QR / UPI app intent."""
    clean_upi = (upi_id or "").strip()
    if not UPI_ID_RE.match(clean_upi):
        raise ValueError("Invalid UPI ID format (expected e.g. name@okicici or 98xxxx@ybl).")
    if amount <= 0:
        raise ValueError("Payment amount must be greater than 0.")

    params = {
        "pa": clean_upi,
        "pn": (payee_name or "Finco Savings Vault").strip()[:50],
        "am": f"{float(amount):.2f}",
        "cu": "INR",
        "tn": (note or "Goal Deposit").strip()[:60],
    }
    return f"upi://pay?{urlencode(params)}"


def verify_razorpay_hmac(message: str, signature: str, secret: str) -> bool:
    """Verify Razorpay HMAC-SHA256 signature in constant time."""
    if not message or not signature or not secret:
        return False
    expected = hmac.new(
        secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def _razorpay_request(
    method: str,
    path: str,
    key_id: str,
    key_secret: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not key_id or not key_secret:
        raise ValueError(
            "Razorpay API keys are not configured. Add RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET or configure them in Goal Payment Settings."
        )
    url = f"{RAZORPAY_API_BASE}{path}"
    with httpx.Client(timeout=20.0) as client:
        resp = client.request(
            method=method.upper(),
            url=url,
            auth=(key_id, key_secret),
            json=payload,
        )
    if resp.status_code >= 400:
        detail = f"Razorpay API error ({resp.status_code})"
        try:
            err_json = resp.json()
            detail = err_json.get("error", {}).get("description") or detail
        except Exception:
            pass
        raise RuntimeError(detail)
    return resp.json()


def create_razorpay_order(
    amount_inr: float,
    receipt: str,
    notes: Dict[str, Any],
    key_id: str,
    key_secret: str,
) -> Dict[str, Any]:
    amount_paise = max(100, int(round(float(amount_inr) * 100)))
    return _razorpay_request(
        "POST",
        "/orders",
        key_id=key_id,
        key_secret=key_secret,
        payload={
            "amount": amount_paise,
            "currency": "INR",
            "receipt": receipt[:40],
            "notes": notes,
        },
    )


def create_razorpay_subscription_mandate(
    goal_title: str,
    monthly_amount_inr: float,
    total_count: int,
    notes: Dict[str, Any],
    key_id: str,
    key_secret: str,
) -> Dict[str, Any]:
    amount_paise = max(100, int(round(float(monthly_amount_inr) * 100)))
    plan = _razorpay_request(
        "POST",
        "/plans",
        key_id=key_id,
        key_secret=key_secret,
        payload={
            "period": "monthly",
            "interval": 1,
            "item": {
                "name": f"Finco Goal: {goal_title[:60]}",
                "amount": amount_paise,
                "currency": "INR",
                "description": f"Monthly automated savings for {goal_title[:80]}",
            },
        },
    )
    sub = _razorpay_request(
        "POST",
        "/subscriptions",
        key_id=key_id,
        key_secret=key_secret,
        payload={
            "plan_id": plan["id"],
            "total_count": max(1, min(120, int(total_count))),
            "customer_notify": 1,
            "notes": notes,
        },
    )
    return {
        "plan_id": plan["id"],
        "subscription_id": sub["id"],
        "status": sub.get("status", "created"),
        "short_url": sub.get("short_url"),
        "key_id": key_id,
        "monthly_amount": round(amount_paise / 100.0, 2),
    }


def cancel_razorpay_subscription(
    subscription_id: str, key_id: str, key_secret: str
) -> Dict[str, Any]:
    return _razorpay_request(
        "POST",
        f"/subscriptions/{subscription_id}/cancel",
        key_id=key_id,
        key_secret=key_secret,
        payload={"cancel_at_cycle_end": 0},
    )
