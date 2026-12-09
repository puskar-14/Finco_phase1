from fastapi.testclient import TestClient

from app import main as main_mod
from app.main import app


def test_google_auth_config_new_user_existing_user_and_2fa(monkeypatch):
    with TestClient(app) as client:
        # 1. Without GOOGLE_CLIENT_ID configured
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        cfg_off = client.get("/api/auth/google/config")
        assert cfg_off.status_code == 200
        assert cfg_off.json() == {"enabled": False, "client_id": ""}

        no_cfg = client.post("/api/auth/google", json={"credential": "x" * 30})
        assert no_cfg.status_code == 503

        # 2. With GOOGLE_CLIENT_ID configured + verified Google ID token
        monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")
        cfg_on = client.get("/api/auth/google/config")
        assert cfg_on.status_code == 200
        assert cfg_on.json()["enabled"] is True
        assert cfg_on.json()["client_id"] == "test-google-client-id.apps.googleusercontent.com"

        def fake_verify_google(id_token: str, expected_client_id: str) -> dict:
            assert expected_client_id == "test-google-client-id.apps.googleusercontent.com"
            return {
                "email": "google.user@gmail.com",
                "full_name": "Google User",
                "sub": "google-sub-123",
            }

        monkeypatch.setattr(main_mod, "verify_google_id_token", fake_verify_google)

        first_res = client.post("/api/auth/google", json={"credential": "valid-id-token-" * 3})
        assert first_res.status_code == 200
        first_data = first_res.json()
        assert first_data["is_new_user"] is True
        assert first_data["user"]["email"] == "google.user@gmail.com"
        assert first_data["user"]["role"] == "user"
        assert first_data["user"]["has_recovery_code"] is False
        assert "recovery_code" not in first_data
        headers = {"Authorization": f"Bearer {first_data['access_token']}"}
        assert client.get("/api/auth/me", headers=headers).status_code == 200

        # 3. Existing user logs in via Google again -> no new recovery code
        second_res = client.post("/api/auth/google", json={"credential": "valid-id-token-" * 3})
        assert second_res.status_code == 200
        second_data = second_res.json()
        assert second_data["is_new_user"] is False
        assert "recovery_code" not in second_data

        # 4. If user enables 2FA, Google sign-in still requires 2FA OTP challenge
        sent_otps = []
        monkeypatch.setattr(
            main_mod,
            "send_email_otp",
            lambda email, code, purpose: (sent_otps.append(code) or {"delivery_mode": "email", "message": "Sent"}),
        )
        assert (
            client.post(
                "/api/auth/2fa/request-enable",
                headers=headers,
                json={"email": "google.user@gmail.com"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/auth/2fa/verify-enable",
                headers=headers,
                json={"code": sent_otps[-1]},
            ).status_code
            == 200
        )

        third_res = client.post("/api/auth/google", json={"credential": "valid-id-token-" * 3})
        assert third_res.status_code == 200
        assert third_res.json()["requires_2fa"] is True
        assert "access_token" not in third_res.json()
