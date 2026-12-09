from fastapi.testclient import TestClient

from app import main as main_mod
from app.main import app


def test_email_otp_two_factor_activation_login_and_disable(monkeypatch):
    sent_emails = []

    def fake_send_email_otp(recipient_email: str, code: str, purpose_label: str) -> dict:
        sent_emails.append({"email": recipient_email, "code": code, "purpose": purpose_label})
        return {
            "delivery_mode": "email",
            "message": f"A 6-digit verification code has been sent to {recipient_email}.",
        }

    monkeypatch.setattr(main_mod, "send_email_otp", fake_send_email_otp)

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "twofa.user@finai.local",
                "full_name": "Two Factor User",
                "password": "password123",
            },
        )
        assert reg.status_code == 200
        assert reg.json()["user"]["two_factor_enabled"] is False
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 0. Entering wrong email on request-enable is rejected
        wrong_email = client.post(
            "/api/auth/2fa/request-enable",
            headers=headers,
            json={"email": "someone.else@finai.local"},
        )
        assert wrong_email.status_code == 400

        # 1. Confirm account email -> sends OTP via email (and does NOT leak code in JSON)
        req_en = client.post(
            "/api/auth/2fa/request-enable",
            headers=headers,
            json={"email": "twofa.user@finai.local"},
        )
        assert req_en.status_code == 200
        en_data = req_en.json()
        assert en_data["sent"] is True
        assert "preview_code" not in en_data
        code = sent_emails[-1]["code"]
        assert len(code) == 6

        # Wrong OTP fails
        bad_en = client.post(
            "/api/auth/2fa/verify-enable",
            headers=headers,
            json={"code": "000000"},
        )
        assert bad_en.status_code == 400

        # Valid OTP activates 2FA
        ver_en = client.post(
            "/api/auth/2fa/verify-enable",
            headers=headers,
            json={"code": code},
        )
        assert ver_en.status_code == 200
        assert ver_en.json()["two_factor_enabled"] is True
        assert ver_en.json()["user"]["two_factor_enabled"] is True

        # 2. Login requires 2FA step and does NOT return access_token or code
        login1 = client.post(
            "/api/auth/login",
            json={"email": "twofa.user@finai.local", "password": "password123"},
        )
        assert login1.status_code == 200
        l1 = login1.json()
        assert l1["requires_2fa"] is True
        assert "access_token" not in l1
        assert "preview_code" not in l1
        challenge = l1["challenge_token"]

        # Resend code works
        resend = client.post(
            "/api/auth/2fa/login-resend",
            json={"challenge_token": challenge},
        )
        assert resend.status_code == 200
        assert "preview_code" not in resend.json()
        new_login_code = sent_emails[-1]["code"]

        # Verify login OTP returns full access_token
        login2 = client.post(
            "/api/auth/2fa/login-verify",
            json={"challenge_token": challenge, "code": new_login_code},
        )
        assert login2.status_code == 200
        assert "access_token" in login2.json()
        assert login2.json()["user"]["two_factor_enabled"] is True
        headers2 = {"Authorization": f"Bearer {login2.json()['access_token']}"}

        # 3. Confirm account email & verify disable 2FA
        assert (
            client.post(
                "/api/auth/2fa/request-disable",
                headers=headers2,
                json={"email": "wrong@finai.local"},
            ).status_code
            == 400
        )
        req_dis = client.post(
            "/api/auth/2fa/request-disable",
            headers=headers2,
            json={"email": "twofa.user@finai.local"},
        )
        assert req_dis.status_code == 200
        dis_code = sent_emails[-1]["code"]

        ver_dis = client.post(
            "/api/auth/2fa/verify-disable",
            headers=headers2,
            json={"code": dis_code},
        )
        assert ver_dis.status_code == 200
        assert ver_dis.json()["two_factor_enabled"] is False

        # 4. Subsequent login skips 2FA
        login3 = client.post(
            "/api/auth/login",
            json={"email": "twofa.user@finai.local", "password": "password123"},
        )
        assert login3.status_code == 200
        assert "access_token" in login3.json()
        assert "requires_2fa" not in login3.json()
