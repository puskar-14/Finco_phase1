from fastapi.testclient import TestClient

from app.main import app


def _login(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_support_inquiries_guest_user_and_admin_flow():
    with TestClient(app) as client:
        # 1. Unauthenticated guest on login page submits inquiry
        guest_res = client.post(
            "/api/support/inquiries",
            json={
                "name": "Guest Visitor",
                "email": "guest@example.com",
                "category": "Account & Security",
                "subject": "Cannot find recovery code",
                "message": "Where do I enter my recovery key on the login screen?",
            },
        )
        assert guest_res.status_code == 201
        guest_inq = guest_res.json()
        assert guest_inq["account_type"] == "guest"
        assert guest_inq["status"] == "open"
        assert guest_inq["user_id"] is None

        # 2. Logged-in user submits inquiry
        user_headers = _login(client, "user@finai.local", "user123")
        user_res = client.post(
            "/api/support/inquiries",
            headers=user_headers,
            json={
                "name": "Demo User",
                "email": "user@finai.local",
                "category": "Statements & Categorisation",
                "subject": "CSV upload question",
                "message": "Does Finco merge overlapping dates automatically?",
            },
        )
        assert user_res.status_code == 201
        user_inq = user_res.json()
        assert user_inq["account_type"] == "registered"
        assert user_inq["status"] == "open"

        # 3. Non-admin user cannot access admin inquiries endpoint
        forbidden = client.get("/api/admin/inquiries", headers=user_headers)
        assert forbidden.status_code == 403

        # 4. Admin sees both guest and user inquiries
        admin_headers = _login(client, "admin@finai.local", "admin123")
        list_res = client.get("/api/admin/inquiries", headers=admin_headers)
        assert list_res.status_code == 200
        body = list_res.json()
        assert body["counts"]["open"] >= 2
        subjects = [item["subject"] for item in body["items"]]
        assert "Cannot find recovery code" in subjects
        assert "CSV upload question" in subjects

        # 5. Admin replies and resolves the user's inquiry
        patch_res = client.patch(
            f"/api/admin/inquiries/{user_inq['id']}",
            headers=admin_headers,
            json={
                "status": "resolved",
                "admin_reply": "Yes, overlapping statement dates are deduplicated automatically.",
            },
        )
        assert patch_res.status_code == 200
        updated = patch_res.json()
        assert updated["status"] == "resolved"
        assert "deduplicated automatically" in updated["admin_reply"]

        # 6. Logged-in user sees the admin reply in their inquiry history
        mine_res = client.get("/api/support/inquiries/mine", headers=user_headers)
        assert mine_res.status_code == 200
        mine_items = mine_res.json()["items"]
        match = next(i for i in mine_items if i["id"] == user_inq["id"])
        assert match["status"] == "resolved"
        assert "deduplicated automatically" in match["admin_reply"]
