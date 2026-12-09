import hashlib
import hmac
import json
from fastapi.testclient import TestClient

import app.payments as payments_mod
from app.main import app


def _login_user(client: TestClient) -> dict:
    res = client.post(
        "/api/auth/login",
        json={"email": "user@finai.local", "password": "user123"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _sign(msg: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()


def test_upi_qr_and_razorpay_mandate_flows(monkeypatch):
    test_secret = "rzp_test_secret_123456"
    monkeypatch.setenv("FINCO_UPI_ID", "puskar.vault@okicici")
    monkeypatch.setenv("FINCO_UPI_NAME", "Puskar Vault")
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_FincoDemo123")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", test_secret)
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", test_secret)

    # Mock Razorpay REST requests inside app.payments cleanly without touching TestClient
    def fake_rzp_request(method, path, key_id, key_secret, payload=None):
        assert key_id == "rzp_test_FincoDemo123"
        assert key_secret == test_secret
        if path == "/orders":
            return {"id": "order_Finco100", "amount": payload["amount"], "currency": "INR"}
        if path == "/plans":
            return {"id": "plan_FincoMonthly1"}
        if path == "/subscriptions":
            return {
                "id": "sub_FincoAuto99",
                "plan_id": payload["plan_id"],
                "status": "created",
                "short_url": "https://rzp.io/i/sub_FincoAuto99",
            }
        if path == "/subscriptions/sub_FincoAuto99/cancel":
            return {"id": "sub_FincoAuto99", "status": "cancelled"}
        raise AssertionError(f"Unexpected Razorpay path: {path}")

    monkeypatch.setattr(payments_mod, "_razorpay_request", fake_rzp_request)

    with TestClient(app) as client:
        headers = _login_user(client)

        # 1. Verify server-configured payment settings (end-user never configures keys/UPI)
        cfg = client.get("/api/payments/config", headers=headers)
        assert cfg.status_code == 200
        assert cfg.json()["razorpay_configured"] is True
        assert cfg.json()["upi_configured"] is True
        assert cfg.json()["mode"] == "test"
        assert cfg.json()["savings_upi_id"] == "puskar.vault@okicici"

        # 2. Create a Piggybank goal
        gres = client.post(
            "/api/goals",
            headers=headers,
            json={
                "title": "UPI & AutoPay Laptop Vault",
                "target_amount": 60000.0,
                "period_type": "yearly",
                "funding_mode": "piggybank",
                "lock_policy": "locked",
                "currency": "₹",
            },
        )
        assert gres.status_code == 201
        gid = gres.json()["id"]

        # 3. Generate UPI deep link -> confirm payment with UTR -> reject duplicate UTR
        link_res = client.post(
            f"/api/goals/{gid}/upi-link",
            headers=headers,
            json={"amount": 2500.0},
        )
        assert link_res.status_code == 200
        assert link_res.json()["upi_uri"].startswith("upi://pay?")
        assert "puskar.vault%40okicici" in link_res.json()["upi_uri"]
        assert "am=2500.00" in link_res.json()["upi_uri"]

        # 3. Generate UPI deep link -> submit UTR for Admin verification (balance stays 0 until Admin approves!)
        conf = client.post(
            f"/api/goals/{gid}/upi-confirm?currency=₹",
            headers=headers,
            json={"amount": 2500.0, "utr": "432198765432"},
        )
        assert conf.status_code == 200
        assert conf.json()["current_amount"] == 0.0
        assert conf.json()["payment_requests"][0]["status"] == "pending"
        req_id = conf.json()["payment_requests"][0]["id"]

        dup = client.post(
            f"/api/goals/{gid}/upi-confirm?currency=₹",
            headers=headers,
            json={"amount": 2500.0, "utr": "432198765432"},
        )
        assert dup.status_code == 400

        # Non-admin user cannot approve payments (403)
        forb = client.post(
            f"/api/admin/goal-payments/{req_id}/approve",
            headers=headers,
            json={"admin_note": "self approve"},
        )
        assert forb.status_code == 403

        # Submit a bogus UTR -> Admin rejects it -> balance stays 0.0
        bogus = client.post(
            f"/api/goals/{gid}/upi-confirm?currency=₹",
            headers=headers,
            json={"amount": 999.0, "utr": "000000111111"},
        )
        assert bogus.status_code == 200
        bogus_id = bogus.json()["payment_requests"][0]["id"]

        admin_login = client.post(
            "/api/auth/login",
            json={"email": "admin@finai.local", "password": "admin123"},
        )
        assert admin_login.status_code == 200
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        queue = client.get("/api/admin/goal-payments?status=pending", headers=admin_headers)
        assert queue.status_code == 200
        assert queue.json()["counts"]["pending"] >= 2

        rej = client.post(
            f"/api/admin/goal-payments/{bogus_id}/reject",
            headers=admin_headers,
            json={"admin_note": "UTR not found in receiver UPI app"},
        )
        assert rej.status_code == 200
        assert rej.json()["status"] == "rejected"
        assert rej.json()["goal_current_amount"] == 0.0

        # Admin approves valid UTR -> balance updates to 2500.0!
        app_res = client.post(
            f"/api/admin/goal-payments/{req_id}/approve",
            headers=admin_headers,
            json={"admin_note": "Matched in receiver UPI"},
        )
        assert app_res.status_code == 200
        assert app_res.json()["status"] == "approved"
        assert app_res.json()["goal_current_amount"] == 2500.0

        g_after_adm = next(
            g for g in client.get("/api/goals?currency=₹", headers=headers).json()["goals"] if g["id"] == gid
        )
        assert g_after_adm["current_amount"] == 2500.0
        assert g_after_adm["ledger"][0]["payment_method"] == "upi_qr"
        assert g_after_adm["ledger"][0]["payment_ref"] == "432198765432"

        # 4. Razorpay One-Time Order + HMAC Verification
        ord_res = client.post(
            f"/api/goals/{gid}/razorpay/order",
            headers=headers,
            json={"amount": 1500.0},
        )
        assert ord_res.status_code == 200
        assert ord_res.json()["order_id"] == "order_Finco100"

        bad_ver = client.post(
            f"/api/goals/{gid}/razorpay/verify-payment?currency=₹",
            headers=headers,
            json={
                "razorpay_order_id": "order_Finco100",
                "razorpay_payment_id": "pay_Finco001",
                "razorpay_signature": "deadbeef1234",
                "amount": 1500.0,
            },
        )
        assert bad_ver.status_code == 400

        valid_sig = _sign("order_Finco100|pay_Finco001", test_secret)
        ok_ver = client.post(
            f"/api/goals/{gid}/razorpay/verify-payment?currency=₹",
            headers=headers,
            json={
                "razorpay_order_id": "order_Finco100",
                "razorpay_payment_id": "pay_Finco001",
                "razorpay_signature": valid_sig,
                "amount": 1500.0,
            },
        )
        assert ok_ver.status_code == 200
        assert ok_ver.json()["current_amount"] == 4000.0

        # 5. Razorpay UPI AutoPay Subscription Mandate + Webhook recurring charge (idempotent!)
        man_res = client.post(
            f"/api/goals/{gid}/razorpay/mandate",
            headers=headers,
            json={"monthly_amount": 5000.0, "total_count": 12},
        )
        assert man_res.status_code == 200
        assert man_res.json()["subscription_id"] == "sub_FincoAuto99"

        webhook_body = json.dumps(
            {
                "event": "subscription.charged",
                "payload": {
                    "subscription": {"entity": {"id": "sub_FincoAuto99", "notes": {"goal_id": str(gid)}}},
                    "payment": {"entity": {"id": "pay_RecurringMonth1", "amount": 500000}},
                },
            }
        )
        wh_sig = _sign(webhook_body, test_secret)
        wh_res = client.post(
            "/api/webhooks/razorpay",
            content=webhook_body,
            headers={"X-Razorpay-Signature": wh_sig, "Content-Type": "application/json"},
        )
        assert wh_res.status_code == 200
        assert wh_res.json()["matched_goal"] is True

        # Replay identical webhook -> idempotent (balance remains 9000.0, not 14000.0)
        wh_dup = client.post(
            "/api/webhooks/razorpay",
            content=webhook_body,
            headers={"X-Razorpay-Signature": wh_sig, "Content-Type": "application/json"},
        )
        assert wh_dup.status_code == 200

        goals_after = client.get("/api/goals?currency=₹", headers=headers).json()["goals"]
        target_goal = next(g for g in goals_after if g["id"] == gid)
        assert target_goal["current_amount"] == 9000.0
        assert target_goal["gateway_mandate_status"] == "active"

        # 6. Cancel Razorpay AutoPay Mandate cleanly
        cancel_res = client.post(
            f"/api/goals/{gid}/razorpay/cancel-mandate?currency=₹",
            headers=headers,
            json={},
        )
        assert cancel_res.status_code == 200
        assert cancel_res.json()["gateway_mandate_status"] == "cancelled"
