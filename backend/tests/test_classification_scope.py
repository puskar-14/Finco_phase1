from fastapi.testclient import TestClient

from app import main as main_mod
from app.main import app


def _login(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_classify_just_one_vs_apply_to_all_preserves_specific_purchases(monkeypatch):
    sent_codes = []

    def fake_send_email_otp(recipient_email: str, code: str, purpose_label: str) -> dict:
        sent_codes.append(code)
        return {
            "delivery_mode": "email",
            "message": f"A 6-digit verification code has been sent to {recipient_email}.",
        }

    monkeypatch.setattr(main_mod, "send_email_otp", fake_send_email_otp)

    with TestClient(app) as client:
        # Register isolated user via email OTP so vendor rules start clean
        req = client.post(
            "/api/auth/register/request-otp",
            json={
                "email": "raju_shop_user@finai.local",
                "full_name": "Raju Customer",
                "password": "password123",
            },
        )
        assert req.status_code == 200
        reg = client.post(
            "/api/auth/register/verify-otp",
            json={
                "challenge_token": req.json()["challenge_token"],
                "code": sent_codes[-1],
            },
        )
        assert reg.status_code == 200
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # Create 3 transactions at the same merchant "Raju Shop"
        tx_ids = []
        for idx in range(3):
            r = client.post(
                "/api/transactions/manual",
                headers=headers,
                json={
                    "tx_date": f"2026-02-0{idx + 1}",
                    "tx_time": "11:00",
                    "description": "UPI payment to Raju Shop",
                    "merchant": "Raju Shop",
                    "amount": 120.0 + idx * 50,
                    "tx_type": "debit",
                },
            )
            assert r.status_code == 200
            tx_ids.append(r.json()["id"])

        # Preview matching count for tx 0 -> should detect the other 2 Raju Shop rows
        match_res = client.get(f"/api/transactions/{tx_ids[0]}/matching-count", headers=headers)
        assert match_res.status_code == 200
        assert match_res.json()["matching_count"] == 2
        assert match_res.json()["has_existing_rule"] is False

        # 1. First classify tx 0 as Food with apply_to_all=True -> all 3 become Food
        c1 = client.patch(
            f"/api/transactions/{tx_ids[0]}/classify",
            headers=headers,
            json={"category": "Food", "apply_to_all": True},
        )
        assert c1.status_code == 200
        assert c1.json()["propagated_count"] == 2
        assert c1.json()["applied_to_all"] is True

        # 2. Change tx 1 specifically to Shopping (e.g. groceries) with apply_to_all=False
        c2 = client.patch(
            f"/api/transactions/{tx_ids[1]}/classify",
            headers=headers,
            json={"category": "Shopping", "apply_to_all": False},
        )
        assert c2.status_code == 200
        assert c2.json()["propagated_count"] == 0
        assert c2.json()["applied_to_all"] is False

        # Verify tx 0 and tx 2 stay Food while tx 1 is Shopping
        all_txs = client.get("/api/transactions", headers=headers).json()["items"]
        cat_by_id = {t["id"]: t["category"] for t in all_txs}
        assert cat_by_id[tx_ids[0]] == "Food"
        assert cat_by_id[tx_ids[1]] == "Shopping"
        assert cat_by_id[tx_ids[2]] == "Food"

        # 3. Verify vendor rule for Raju Shop is still Food for new uploads
        r4 = client.post(
            "/api/transactions/manual",
            headers=headers,
            json={
                "tx_date": "2026-02-10",
                "tx_time": "12:00",
                "description": "UPI payment to Raju Shop",
                "merchant": "Raju Shop",
                "amount": 90.0,
                "tx_type": "debit",
            },
        )
        assert r4.status_code == 200
        assert r4.json()["category"] == "Food"
