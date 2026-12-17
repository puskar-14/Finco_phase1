from fastapi.testclient import TestClient

from app import main as main_mod
from app.main import app


def test_account_and_data_deletion_requires_delete_confirmation(monkeypatch):
    sent_codes = []

    def fake_send_email_otp(recipient_email: str, code: str, purpose_label: str) -> dict:
        sent_codes.append(code)
        return {
            "delivery_mode": "email",
            "message": f"A 6-digit verification code has been sent to {recipient_email}.",
        }

    monkeypatch.setattr(main_mod, "send_email_otp", fake_send_email_otp)

    with TestClient(app) as client:
        # 1. Register a fresh user via 2-step email OTP confirmation
        req_res = client.post(
            "/api/auth/register/request-otp",
            json={
                "email": "delete_me@finai.local",
                "full_name": "Delete Me",
                "password": "password123",
            },
        )
        assert req_res.status_code == 200
        reg_res = client.post(
            "/api/auth/register/verify-otp",
            json={
                "challenge_token": req_res.json()["challenge_token"],
                "code": sent_codes[-1],
            },
        )
        assert reg_res.status_code == 200
        token = reg_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 2. Add a manual transaction, goal, and support inquiry for this user
        tx_res = client.post(
            "/api/transactions/manual",
            headers=headers,
            json={
                "tx_date": "2026-01-10",
                "tx_time": "10:30",
                "description": "Morning Coffee",
                "merchant": "Cafe",
                "amount": 150.0,
                "tx_type": "debit",
            },
        )
        assert tx_res.status_code == 200

        goal_res = client.post(
            "/api/goals",
            headers=headers,
            json={
                "title": "Temp Goal",
                "target_amount": 5000.0,
                "period_type": "monthly",
                "duration_months": 1,
                "funding_mode": "piggybank",
                "lock_policy": "emergency_flexible",
            },
        )
        assert goal_res.status_code == 201

        inq_res = client.post(
            "/api/support/inquiries",
            headers=headers,
            json={
                "name": "Delete Me",
                "email": "delete_me@finai.local",
                "category": "General",
                "subject": "Before delete",
                "message": "Testing cleanup on account delete.",
            },
        )
        assert inq_res.status_code == 201

        # 3. Wrong confirmation text is rejected
        bad_del = client.request(
            "DELETE",
            "/api/auth/account",
            headers=headers,
            json={"confirmation_text": "nope"},
        )
        assert bad_del.status_code == 400

        # 4. Exact 'delete' permanently removes account and all user data
        ok_del = client.request(
            "DELETE",
            "/api/auth/account",
            headers=headers,
            json={"confirmation_text": "delete"},
        )
        assert ok_del.status_code == 200
        assert ok_del.json()["deleted"] is True

        # 5. Token and login no longer work
        assert client.get("/api/auth/me", headers=headers).status_code == 401
        login_after = client.post(
            "/api/auth/login",
            json={"email": "delete_me@finai.local", "password": "password123"},
        )
        assert login_after.status_code == 401
