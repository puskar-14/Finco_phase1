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


def test_forgot_password_supports_email_otp_and_recovery_key(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_mod

    sent_emails = []

    def fake_send_email_otp(recipient_email: str, code: str, purpose_label: str) -> dict:
        sent_emails.append({"to": recipient_email, "code": code, "purpose": purpose_label})
        return {
            "delivery_mode": "email",
            "message": f"A 6-digit verification code has been sent to {recipient_email}.",
        }

    monkeypatch.setenv("SMTP_HOST", "in-v3.mailjet.com")
    monkeypatch.setenv("SMTP_USER", "test-api-key")
    monkeypatch.setenv("SMTP_PASSWORD", "test-secret")
    monkeypatch.setattr(main_mod, "send_email_otp", fake_send_email_otp)

    with TestClient(main_mod.app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "reset.both@finai.local",
                "full_name": "Reset Tester",
                "password": "oldpassword1",
            },
        )
        assert reg.status_code == 200
        old_token = reg.json()["access_token"]
        old_headers = {"Authorization": f"Bearer {old_token}"}

        # 1. Option A: Forgot password via Email OTP
        req_otp = client.post(
            "/api/auth/reset-password/request-otp",
            json={"email": "reset.both@finai.local"},
        )
        assert req_otp.status_code == 200
        assert req_otp.json()["sent"] is True
        otp_code = sent_emails[-1]["code"]

        # Wrong OTP is rejected
        bad_ver = client.post(
            "/api/auth/reset-password/verify-otp",
            json={
                "email": "reset.both@finai.local",
                "code": "000000",
                "new_password": "newpassword2",
            },
        )
        assert bad_ver.status_code == 400

        # Correct OTP resets password and invalidates old sessions
        ok_ver = client.post(
            "/api/auth/reset-password/verify-otp",
            json={
                "email": "reset.both@finai.local",
                "code": otp_code,
                "new_password": "newpassword2",
            },
        )
        assert ok_ver.status_code == 200
        assert ok_ver.json()["reset"] is True
        assert ok_ver.json()["method"] == "email_otp"

        # Old JWT is revoked
        assert client.get("/api/auth/me", headers=old_headers).status_code == 401

        # New password works
        login_new = client.post(
            "/api/auth/login",
            json={"email": "reset.both@finai.local", "password": "newpassword2"},
        )
        assert login_new.status_code == 200
        headers2 = {"Authorization": f"Bearer {login_new.json()['access_token']}"}

        # 2. Option B: Recovery Key still works too
        rec = client.post("/api/auth/recovery-code/regenerate", headers=headers2)
        assert rec.status_code == 200
        rec_key = rec.json()["recovery_code"]

        res_key = client.post(
            "/api/auth/reset-password",
            json={
                "email": "reset.both@finai.local",
                "recovery_code": rec_key,
                "new_password": "newpassword3",
            },
        )
        assert res_key.status_code == 200
        assert res_key.json()["reset"] is True
        assert res_key.json()["method"] == "recovery_key"
        assert res_key.json()["new_recovery_code"].startswith("FINCO-")

        assert (
            client.post(
                "/api/auth/login",
                json={"email": "reset.both@finai.local", "password": "newpassword3"},
            ).status_code
            == 200
        )


def test_mailjet_https_api_delivery(monkeypatch):
    import app.auth as auth_mod

    captured = {}

    class FakeResp:
        status_code = 200

        @staticmethod
        def json():
            return {"Messages": [{"Status": "success"}]}

    class FakeClient:
        def __init__(self, **kwargs):
            captured["auth"] = kwargs.get("auth")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None):
            captured["url"] = url
            captured["json"] = json
            return FakeResp()

    monkeypatch.setenv("SMTP_HOST", "in-v3.mailjet.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "mj_pub_key")
    monkeypatch.setenv("SMTP_PASSWORD", "mj_priv_key")
    monkeypatch.setenv("SMTP_FROM", "sender@example.com")
    monkeypatch.setattr(auth_mod.httpx, "Client", FakeClient)

    res = auth_mod.send_email_otp("user@example.com", "654321", "resetting your password")
    assert res["delivery_mode"] == "email"
    assert captured["url"] == "https://api.mailjet.com/v3.1/send"
    assert captured["auth"] == ("mj_pub_key", "mj_priv_key")
    assert captured["json"]["Messages"][0]["From"]["Email"] == "sender@example.com"
    assert captured["json"]["Messages"][0]["To"][0]["Email"] == "user@example.com"
    assert "654321" in captured["json"]["Messages"][0]["Subject"]
