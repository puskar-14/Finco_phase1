from fastapi.testclient import TestClient

from app.main import app


def _login(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_notifications_on_goal_completion_and_inquiry_resolve():
    with TestClient(app) as client:
        user_headers = _login(client, "user@finai.local", "user123")
        admin_headers = _login(client, "admin@finai.local", "admin123")

        # Clear any pre-existing notifications for clean counts
        assert client.delete("/api/notifications/clear", headers=user_headers).status_code == 200
        assert client.delete("/api/notifications/clear", headers=admin_headers).status_code == 200

        # 1. User creates and completes a goal -> user gets goal_completed notification
        g_res = client.post(
            "/api/goals",
            headers=user_headers,
            json={
                "title": "Laptop Upgrade",
                "target_amount": 1000.0,
                "period_type": "monthly",
                "duration_months": 1,
                "funding_mode": "piggybank",
                "lock_policy": "emergency_flexible",
            },
        )
        assert g_res.status_code == 201
        goal_id = g_res.json()["id"]

        comp_res = client.post(f"/api/goals/{goal_id}/complete", headers=user_headers)
        assert comp_res.status_code == 200

        u_notifs = client.get("/api/notifications", headers=user_headers).json()
        assert u_notifs["unread_count"] >= 1
        assert any(
            n["kind"] == "goal_completed" and "Laptop Upgrade" in n["title"]
            for n in u_notifs["items"]
        )

        # 2. User submits inquiry -> Admin gets inquiry_new notification
        inq_res = client.post(
            "/api/support/inquiries",
            headers=user_headers,
            json={
                "name": "Demo User",
                "email": "user@finai.local",
                "category": "Goals & Payments",
                "subject": "Verify my goal status",
                "message": "Please check my Laptop Upgrade goal.",
            },
        )
        assert inq_res.status_code == 201
        inq_id = inq_res.json()["id"]

        a_notifs = client.get("/api/notifications", headers=admin_headers).json()
        assert a_notifs["unread_count"] >= 1
        assert any(
            n["kind"] == "inquiry_new" and "Verify my goal status" in n["title"]
            for n in a_notifs["items"]
        )

        # 3. Admin resolves inquiry -> User gets inquiry_update notification
        patch_res = client.patch(
            f"/api/admin/inquiries/{inq_id}",
            headers=admin_headers,
            json={"status": "resolved", "admin_reply": "Everything looks complete!"},
        )
        assert patch_res.status_code == 200

        u_notifs_after = client.get("/api/notifications", headers=user_headers).json()
        assert any(
            n["kind"] == "inquiry_update"
            and "Everything looks complete!" in n["message"]
            and not n["is_read"]
            for n in u_notifs_after["items"]
        )

        # 4. Mark one read & mark all read
        first_id = u_notifs_after["items"][0]["id"]
        read_one = client.patch(f"/api/notifications/{first_id}/read", headers=user_headers)
        assert read_one.status_code == 200
        assert read_one.json()["item"]["is_read"] is True

        read_all = client.post("/api/notifications/read-all", headers=user_headers)
        assert read_all.status_code == 200
        assert read_all.json()["unread_count"] == 0

        # 5. Super Admin promotes demo user to admin and back -> creates admin_audit notifications
        super_headers = _login(client, "finco@superadmin.in", "SuperAdmin123")
        users_list = client.get("/api/admin/overview", headers=super_headers).json()["users"]
        target_user = next(u for u in users_list if u["email"] == "user@finai.local")
        prom_res = client.patch(
            f"/api/admin/users/{target_user['id']}/role",
            headers=super_headers,
            json={"role": "admin"},
        )
        assert prom_res.status_code == 200
        demo_res = client.patch(
            f"/api/admin/users/{target_user['id']}/role",
            headers=super_headers,
            json={"role": "user"},
        )
        assert demo_res.status_code == 200

        a_notifs_after = client.get("/api/notifications", headers=super_headers).json()
        assert any(
            n["kind"] == "admin_audit" and "Account updated" in n["title"]
            for n in a_notifs_after["items"]
        )
        # Re-login demoted user (role change rotates token_version) and verify personal notice only
        user_headers = _login(client, "user@finai.local", "user123")
        u_final = client.get("/api/notifications", headers=user_headers).json()
        assert all(n["target_tab"] != "admin" and n["kind"] != "admin_audit" for n in u_final["items"])
        assert any(
            n["kind"] == "profile_update" and "Account role updated to USER" in n["title"]
            for n in u_final["items"]
        )


def test_strict_user_and_admin_notification_separation(monkeypatch):
    from datetime import date, timedelta
    from app import main as main_mod

    sent_codes = []

    def fake_send_email_otp(recipient_email: str, code: str, purpose_label: str) -> dict:
        sent_codes.append(code)
        return {
            "delivery_mode": "email",
            "message": f"A 6-digit verification code has been sent to {recipient_email}.",
        }

    monkeypatch.setattr(main_mod, "send_email_otp", fake_send_email_otp)

    with TestClient(app) as client:
        admin_headers = _login(client, "admin@finai.local", "admin123")

        # Register two fresh distinct users via email OTP so demo user profile stays untouched
        req1 = client.post(
            "/api/auth/register/request-otp",
            json={
                "email": "notif_u1@finai.local",
                "full_name": "First Notify User",
                "password": "password123",
            },
        )
        assert req1.status_code == 200
        reg1 = client.post(
            "/api/auth/register/verify-otp",
            json={
                "challenge_token": req1.json()["challenge_token"],
                "code": sent_codes[-1],
            },
        )
        assert reg1.status_code == 200
        user1_headers = {"Authorization": f"Bearer {reg1.json()['access_token']}"}

        req2 = client.post(
            "/api/auth/register/request-otp",
            json={
                "email": "notif_u2@finai.local",
                "full_name": "Second Notify User",
                "password": "password123",
            },
        )
        assert req2.status_code == 200
        reg2 = client.post(
            "/api/auth/register/verify-otp",
            json={
                "challenge_token": req2.json()["challenge_token"],
                "code": sent_codes[-1],
            },
        )
        assert reg2.status_code == 200
        user2_headers = {"Authorization": f"Bearer {reg2.json()['access_token']}"}

        # Clear all inboxes
        assert client.delete("/api/notifications/clear", headers=admin_headers).status_code == 200
        assert client.delete("/api/notifications/clear", headers=user1_headers).status_code == 200
        assert client.delete("/api/notifications/clear", headers=user2_headers).status_code == 200

        # A) User 1 adds data manually & updates profile -> only User 1 sees them
        tx_res = client.post(
            "/api/transactions/manual",
            headers=user1_headers,
            json={
                "tx_date": date.today().isoformat(),
                "tx_time": "10:15",
                "description": "Metro Ticket Pass",
                "merchant": "Metro Rail",
                "amount": 250.0,
                "tx_type": "debit",
            },
        )
        assert tx_res.status_code == 200

        prof_res = client.patch(
            "/api/auth/profile",
            headers=user1_headers,
            json={"monthly_income_override": 65000.0},
        )
        assert prof_res.status_code == 200

        # B) User 1 creates goal with target_date in 2 days -> triggers reminder + contribute success
        soon_date = (date.today() + timedelta(days=2)).isoformat()
        g_res = client.post(
            "/api/goals",
            headers=user1_headers,
            json={
                "title": "Exam Fee Fund",
                "target_amount": 5000.0,
                "target_date": soon_date,
                "funding_mode": "piggybank",
                "lock_policy": "emergency_flexible",
            },
        )
        assert g_res.status_code == 201
        goal_id = g_res.json()["id"]

        contrib_res = client.post(
            f"/api/goals/{goal_id}/contribute",
            headers=user1_headers,
            json={"amount": 500.0, "note": "First saving"},
        )
        assert contrib_res.status_code == 200

        # C) User 1 submits UPI QR payment for verification -> ONLY Admin gets verification alert
        upi_res = client.post(
            f"/api/goals/{goal_id}/upi-confirm",
            headers=user1_headers,
            json={"amount": 1000.0, "utr": "UTR9988776655", "note": "UPI transfer"},
        )
        assert upi_res.status_code == 200

        # D) User 1 submits FAQ/support inquiry and Admin answers -> ONLY Admin gets new, ONLY User 1 gets reply
        inq_res = client.post(
            "/api/support/inquiries",
            headers=user1_headers,
            json={
                "name": "First Notify User",
                "email": "notif_u1@finai.local",
                "category": "Profile & Security",
                "subject": "Specific user question",
                "message": "How long does UPI verification take?",
            },
        )
        assert inq_res.status_code == 201
        inq_id = inq_res.json()["id"]

        reply_res = client.patch(
            f"/api/admin/inquiries/{inq_id}",
            headers=admin_headers,
            json={"status": "resolved", "admin_reply": "Usually within a few minutes."},
        )
        assert reply_res.status_code == 200

        u1_items = client.get("/api/notifications", headers=user1_headers).json()["items"]
        u2_items = client.get("/api/notifications", headers=user2_headers).json()["items"]
        a_items = client.get("/api/notifications", headers=admin_headers).json()["items"]

        # Verify User 1 notifications
        assert any(n["kind"] == "statement_upload" and "Data added" in n["title"] for n in u1_items)
        assert any(n["kind"] == "profile_update" and "Profile settings updated" in n["title"] for n in u1_items)
        assert any(n["kind"] == "goal_reminder" and "Exam Fee Fund" in n["title"] for n in u1_items)
        assert any(n["kind"] == "goal_payment" and "Goal payment successful" in n["title"] for n in u1_items)
        assert any(
            n["kind"] == "inquiry_update" and "Usually within a few minutes." in n["message"]
            for n in u1_items
        )
        assert all(n["target_tab"] != "admin" for n in u1_items)

        # Verify User 2 received ZERO of User 1's or Admin's notifications
        assert u2_items == []

        # Verify Admin notifications only include admin events, never User 1's personal events
        assert any(
            n["kind"] == "admin_payment_review" and "UTR9988776655" in n["message"]
            for n in a_items
        )
        assert any(
            n["kind"] == "inquiry_new" and "Specific user question" in n["title"]
            for n in a_items
        )
        assert all(
            n["target_tab"] == "admin"
            and n["kind"] not in ("goal_reminder", "profile_update", "statement_upload", "inquiry_update")
            for n in a_items
        )

        # Verify all notification & user timestamps carry an explicit UTC offset
        for n in u1_items + a_items:
            ts = n["created_at"]
            assert ts and (ts.endswith("Z") or ts.endswith("+00:00")), f"Missing UTC offset in {ts}"
        me_res = client.get("/api/auth/me", headers=user1_headers)
        assert me_res.status_code == 200
        me_ts = me_res.json()["created_at"]
        assert me_ts and (me_ts.endswith("Z") or me_ts.endswith("+00:00"))
