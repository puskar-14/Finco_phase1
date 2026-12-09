from fastapi.testclient import TestClient

from app.main import app


def _login_user(client: TestClient) -> dict:
    res = client.post(
        "/api/auth/login",
        json={"email": "user@finai.local", "password": "user123"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_goals_breakdown_auto_deduct_piggybank_and_lock_policies():
    with TestClient(app) as client:
        headers = _login_user(client)
        # Ensure clean user transactions + sample data for realistic breakdown
        client.delete("/api/transactions/reset/all", headers=headers)
        up = client.post("/api/transactions/upload-sample", headers=headers)
        assert up.status_code == 200

        # 1. Preview breakdown for a Yearly goal -> 12 months, monthly/weekly/daily metrics & cuts
        prev = client.post(
            "/api/goals/preview",
            headers=headers,
            json={
                "title": "Yearly Bike Fund",
                "target_amount": 360000.0,
                "current_amount": 0.0,
                "period_type": "yearly",
                "funding_mode": "piggybank",
                "lock_policy": "emergency_flexible",
                "currency": "₹",
            },
        )
        assert prev.status_code == 200
        pv = prev.json()
        assert pv["effective_months"] == 12
        assert pv["monthly_required"] == 30000.0
        assert pv["weekly_required"] > 0
        assert pv["daily_required"] > 0
        assert pv["affordability_status"] == "Needs Expense Cuts"
        assert len(pv["expense_limits"]) > 0
        assert len(pv["milestones"]) > 0

        # 2. Auto-deduct requires explicit consent
        bad_auto = client.post(
            "/api/goals",
            headers=headers,
            json={
                "title": "Monthly Auto Save",
                "target_amount": 12000.0,
                "period_type": "yearly",
                "funding_mode": "auto_deduct",
                "deduction_day": 5,
                "auto_deduct_authorized": False,
                "lock_policy": "emergency_flexible",
                "currency": "₹",
            },
        )
        assert bad_auto.status_code == 400

        # Create authorized monthly auto-deduct goal and run 1st installment now
        ok_auto = client.post(
            "/api/goals",
            headers=headers,
            json={
                "title": "Monthly Reserve Auto",
                "target_amount": 12000.0,
                "period_type": "yearly",
                "funding_mode": "auto_deduct",
                "deduction_day": 5,
                "auto_deduct_authorized": True,
                "deduct_first_installment_now": True,
                "lock_policy": "emergency_flexible",
                "currency": "₹",
            },
        )
        assert ok_auto.status_code == 201
        auto_goal = ok_auto.json()
        assert auto_goal["funding_mode"] == "auto_deduct"
        assert auto_goal["deduction_day"] == 5
        assert auto_goal["auto_deduct_authorized"] is True
        assert auto_goal["current_amount"] == 1000.0
        assert auto_goal["ledger"][0]["entry_type"] == "auto_deduct"

        # Trigger another scheduled auto-deduct manually
        trig = client.post(
            f"/api/goals/{auto_goal['id']}/trigger-auto-deduct?currency=₹",
            headers=headers,
        )
        assert trig.status_code == 200
        assert trig.json()["current_amount"] == 2000.0

        # Emergency withdraw all money from emergency_flexible goal anytime
        emg_all = client.post(
            f"/api/goals/{auto_goal['id']}/withdraw?currency=₹",
            headers=headers,
            json={"withdraw_all": True, "reason": "Urgent medical expense"},
        )
        assert emg_all.status_code == 200
        emg_data = emg_all.json()
        assert emg_data["current_amount"] == 0.0
        assert emg_data["ledger"][0]["entry_type"] == "emergency_withdraw"

        # 3. Locked Vault + Piggybank: cannot collect ANY money until 100% target reached
        locked_res = client.post(
            "/api/goals",
            headers=headers,
            json={
                "title": "Locked Laptop Piggybank",
                "target_amount": 10000.0,
                "current_amount": 4000.0,
                "period_type": "quarterly",
                "funding_mode": "piggybank",
                "lock_policy": "locked",
                "currency": "₹",
            },
        )
        assert locked_res.status_code == 201
        locked_goal = locked_res.json()
        assert locked_goal["is_unlocked"] is False
        assert locked_goal["current_amount"] == 4000.0

        # Partial or full withdrawal must be blocked (403) while < 100%
        blocked = client.post(
            f"/api/goals/{locked_goal['id']}/withdraw?currency=₹",
            headers=headers,
            json={"withdraw_all": True},
        )
        assert blocked.status_code == 403
        assert "LOCKED" in blocked.json()["detail"]

        # Switching lock_policy away from locked mid-way must also be blocked (403)
        unlock_cheat = client.patch(
            f"/api/goals/{locked_goal['id']}?currency=₹",
            headers=headers,
            json={"lock_policy": "emergency_flexible"},
        )
        assert unlock_cheat.status_code == 403

        # Top up remaining 6000 in piggybank -> unlocks goal!
        topup = client.post(
            f"/api/goals/{locked_goal['id']}/contribute?currency=₹",
            headers=headers,
            json={"amount": 6000.0, "note": "Final savings drop"},
        )
        assert topup.status_code == 200
        topped = topup.json()
        assert topped["current_amount"] == 10000.0
        assert topped["status"] == "completed"
        assert topped["is_unlocked"] is True

        # Now full collection succeeds!
        collect = client.post(
            f"/api/goals/{locked_goal['id']}/withdraw?currency=₹",
            headers=headers,
            json={"withdraw_all": True},
        )
        assert collect.status_code == 200
        collected_goal = collect.json()
        assert collected_goal["current_amount"] == 0.0
        assert collected_goal["status"] == "collected"
        assert collected_goal["ledger"][0]["entry_type"] == "goal_collect"

        # 4. 1-click Complete Goal and Delete Locked Goal cleanly
        quick_goal = client.post(
            "/api/goals",
            headers=headers,
            json={
                "title": "Quick Complete Goal",
                "target_amount": 5000.0,
                "current_amount": 1000.0,
                "period_type": "monthly",
                "funding_mode": "piggybank",
                "lock_policy": "locked",
                "currency": "₹",
            },
        )
        assert quick_goal.status_code == 201
        q_id = quick_goal.json()["id"]

        done_res = client.post(
            f"/api/goals/{q_id}/complete?currency=₹",
            headers=headers,
        )
        assert done_res.status_code == 200
        assert done_res.json()["current_amount"] == 5000.0
        assert done_res.json()["status"] == "completed"
        assert done_res.json()["is_unlocked"] is True

        del_res = client.delete(f"/api/goals/{q_id}", headers=headers)
        assert del_res.status_code == 200
        assert del_res.json()["deleted"] is True
