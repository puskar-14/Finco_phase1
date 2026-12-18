import io
from fastapi.testclient import TestClient

from app.main import app


def test_full_end_to_end_flow():
    with TestClient(app) as client:
        # 1. Login as standard user
        res = client.post(
            "/api/auth/login",
            json={"email": "user@finai.local", "password": "user123"},
        )
        assert res.status_code == 200
        user_token = res.json()["access_token"]
        user_headers = {"Authorization": f"Bearer {user_token}"}

        # Ensure standard user cannot access admin endpoints
        forbidden = client.get("/api/admin/overview", headers=user_headers)
        assert forbidden.status_code == 403

        # Clean slate for user
        client.delete("/api/transactions/reset/all", headers=user_headers)

        # 2. Upload sample dataset via ML classifier
        upload_res = client.post("/api/transactions/upload-sample", headers=user_headers)
        assert upload_res.status_code == 200
        payload = upload_res.json()
        assert payload["total_processed"] >= 30
        assert payload["categorised_count"] >= 20
        assert payload["uncategorised_count"] >= 4

        # Verify transactions returned are sorted by date ascending
        dates = [t["tx_date"] for t in payload["transactions"]]
        assert dates == sorted(dates)

        # Verify expected categories are detected
        detected_cats = {
            t["category"]
            for t in payload["transactions"]
            if t["group_status"] == "categorised"
        }
        for expected in ("Food", "Fast Food", "Travel", "Hotel", "Bills", "People", "Rent", "Income"):
            assert expected in detected_cats, f"Missing expected category: {expected}"

        # 3. Fetch sorted lists and classify an uncategorised transaction
        list_res = client.get("/api/transactions?sort_order=asc", headers=user_headers)
        assert list_res.status_code == 200
        tx_data = list_res.json()
        assert len(tx_data["uncategorised"]) >= 4
        uncat_tx = tx_data["uncategorised"][0]

        cls_res = client.patch(
            f"/api/transactions/{uncat_tx['id']}/classify",
            headers=user_headers,
            json={"category": "Food", "user_notes": "Local corner grocery"},
        )
        assert cls_res.status_code == 200
        updated_tx = cls_res.json()
        assert updated_tx["group_status"] == "categorised"
        assert updated_tx["category"] == "Food"
        assert updated_tx["classification_source"] == "user_classified"

        # 4. Check Dashboard Analytics, AI Finance Score, and Savings-based Loan Advisor
        dash_res = client.get("/api/analytics/dashboard", headers=user_headers)
        assert dash_res.status_code == 200
        dash = dash_res.json()
        assert dash["ai_finance_score"]["score"] > 0
        assert dash["ai_finance_score"]["monthly_expenditure_summary"]["monthly_expense"] > 0
        assert len(dash["ai_finance_score"]["top_spending_drivers"]) > 0
        assert len(dash["ai_finance_score"]["how_to_save_tips"]) > 0
        assert dash["ai_finance_score"]["projected_score"] >= dash["ai_finance_score"]["score"]
        assert len(dash["daily_series"]) > 0
        assert len(dash["category_breakdown"]) >= 7
        assert len(dash["categorised_parameters"]) >= 7
        assert abs(sum(c["count_pct"] for c in dash["categorised_parameters"]) - 100.0) < 0.2
        assert abs(sum(c["amount_pct"] for c in dash["categorised_parameters"]) - 100.0) < 0.2
        assert dash["uncategorised_progress"]["classified_count"] >= 1
        assert dash["uncategorised_progress"]["pending_count"] >= 1
        assert [s["status"] for s in dash["uncategorised_progress"]["series"]] == ["Pending", "Classified"]
        assert abs(sum(s["pct"] for s in dash["uncategorised_progress"]["series"]) - 100.0) < 0.2
        assert dash["loan_recommendation"]["can_take_loan"] is True
        assert dash["loan_recommendation"]["recommended_loan_amount"] > 0

        # 5. Simulate loan with negative savings (high existing EMI -> should NOT recommend loan)
        sim_bad = client.post(
            "/api/analytics/loan-simulate",
            headers=user_headers,
            json={
                "tenure_months": 36,
                "annual_interest_rate": 10.5,
                "desired_loan_amount": 50000,
                "existing_monthly_emi": 20000,
            },
        )
        assert sim_bad.status_code == 200
        assert sim_bad.json()["can_take_loan"] is False
        assert sim_bad.json()["recommended_loan_amount"] == 0.0

        # 6. Admin login & ML Retrain with user feedback
        admin_login = client.post(
            "/api/auth/login",
            json={"email": "admin@finai.local", "password": "admin123"},
        )
        assert admin_login.status_code == 200
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        admin_ov = client.get("/api/admin/overview", headers=admin_headers)
        assert admin_ov.status_code == 200
        assert admin_ov.json()["stats"]["total_users"] >= 2

        retrain = client.post(
            "/api/admin/ml/retrain",
            headers=admin_headers,
            json={"confidence_threshold": 0.42, "reclassify_existing": True},
        )
        assert retrain.status_code == 200
        assert retrain.json()["model"]["user_feedback_samples"] >= 1
        assert retrain.json()["model"]["accuracy"] > 0.7

        # Clean up test user transactions so user starts clean or re-upload works cleanly
        client.delete("/api/transactions/reset/all", headers=user_headers)


def test_user_classification_propagates_to_related_vendor_and_future_uploads():
    csv_data = (
        "date,description,amount,type,merchant\n"
        "2026-11-01,UPI/1001/GANESH PAN BHANDAR,45.00,debit,GANESH PAN BHANDAR\n"
        "2026-11-02,GPAY-GANESH PAN BHANDAR-ganesh@ybl,60.00,debit,\n"
        "2026-11-03,PHONEPE/DR/98213/GANESH PAN BHANDAR CORNER,55.00,debit,\n"
        "2026-11-04,ACH DRAFT 9911 MYSTERY,210.00,debit,MYSTERY\n"
    ).encode("utf-8")

    with TestClient(app) as client:
        res = client.post(
            "/api/auth/login",
            json={"email": "user@finai.local", "password": "user123"},
        )
        assert res.status_code == 200
        headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
        client.delete("/api/transactions/reset/all", headers=headers)

        up = client.post(
            "/api/transactions/upload",
            headers=headers,
            files={"file": ("ganesh.csv", io.BytesIO(csv_data), "text/csv")},
        )
        assert up.status_code == 200

        # Fetch transactions and pick the first Ganesh Pan Bhandar row
        list_res = client.get("/api/transactions?sort_order=asc", headers=headers)
        items = list_res.json()["items"]
        ganesh_first = next(t for t in items if "GANESH PAN BHANDAR" in t["description"])

        # User classifies one Ganesh Pan Bhandar row as Food
        cls_res = client.patch(
            f"/api/transactions/{ganesh_first['id']}/classify",
            headers=headers,
            json={"category": "Food"},
        )
        assert cls_res.status_code == 200
        cls_json = cls_res.json()
        assert cls_json["category"] == "Food"
        assert cls_json["propagated_count"] == 2
        assert cls_json["vendor_pattern"] == "ganesh pan bhandar"

        # Verify all 3 Ganesh Pan Bhandar rows are now Food, while MYSTERY stays uncategorised
        after = client.get("/api/transactions?sort_order=asc", headers=headers).json()
        ganesh_rows = [t for t in after["items"] if "GANESH PAN BHANDAR" in t["description"]]
        assert len(ganesh_rows) == 3
        assert all(t["group_status"] == "categorised" and t["category"] == "Food" for t in ganesh_rows)

        mystery_row = next(t for t in after["items"] if "MYSTERY" in t["description"])
        assert mystery_row["group_status"] == "uncategorised"

        # Verify a brand new upload with Ganesh Pan Bhandar is automatically classified as Food
        future_csv = "date,description,amount,type,merchant\n2026-12-01,UPI/77123/GANESH PAN BHANDAR,75.00,debit,\n".encode("utf-8")
        up2 = client.post(
            "/api/transactions/upload",
            headers=headers,
            files={"file": ("future.csv", io.BytesIO(future_csv), "text/csv")},
        )
        assert up2.status_code == 200
        assert up2.json()["categorised_count"] == 1
        assert up2.json()["transactions"][0]["category"] == "Food"
        assert up2.json()["transactions"][0]["classification_source"] == "user_rule"

        # Clean up test user transactions & rules
        rules = client.get("/api/vendor-rules", headers=headers).json()
        for r in rules:
            client.delete(f"/api/vendor-rules/{r['id']}", headers=headers)
        client.delete("/api/transactions/reset/all", headers=headers)


def test_transaction_time_parsing_and_chronological_sorting():
    # Test both embedded timestamp and separate time column on same date
    csv_bytes = (
        "date,description,amount,type,merchant\n"
        "2026-11-05 21:30:00,Raj Dhaba Dinner,350.00,debit,Raj Dhaba\n"
        "2026-11-05 08:15:00,Starbucks Morning Coffee,12.00,debit,Starbucks\n"
        "2026-11-05 13:45:10,Fast Food Center Lunch,95.00,debit,Fast Food Center\n"
    ).encode("utf-8")

    with TestClient(app) as client:
        res = client.post(
            "/api/auth/login",
            json={"email": "user@finai.local", "password": "user123"},
        )
        headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
        client.delete("/api/transactions/reset/all", headers=headers)

        up = client.post(
            "/api/transactions/upload",
            headers=headers,
            files={"file": ("timed.csv", io.BytesIO(csv_bytes), "text/csv")},
        )
        assert up.status_code == 200
        listed = client.get("/api/transactions?sort_order=asc", headers=headers).json()
        times = [t["tx_time"] for t in listed["items"]]
        assert times == ["08:15:00", "13:45:10", "21:30:00"]

        # Verify manual entry with explicit tx_time
        m_res = client.post(
            "/api/transactions/manual",
            headers=headers,
            json={
                "tx_date": "2026-11-05",
                "tx_time": "06:30:00",
                "description": "Uber Cab Early Morning",
                "amount": 180.0,
                "tx_type": "debit",
                "merchant": "Uber",
            },
        )
        assert m_res.status_code == 200
        assert m_res.json()["tx_time"] == "06:30:00"

        listed2 = client.get("/api/transactions?sort_order=asc", headers=headers).json()
        assert [t["tx_time"] for t in listed2["items"]] == [
            "06:30:00",
            "08:15:00",
            "13:45:10",
            "21:30:00",
        ]
        client.delete("/api/transactions/reset/all", headers=headers)


def test_split_debit_credit_columns_and_footer_statement_upload():
    bank_csv = (
        "Transaction_ID,Date,Time,Date_Time,Description,Merchant_or_Payee,UPI_ID,Transaction_Type,Debit_INR,Credit_INR,Balance_INR,Category,Payment_Mode,Status,Reference_Number\n"
        "TXN000006,01-09-2026,07:35:12,2026-09-01 07:35:12,UPI PAYMENT TO LOCAL GROCERY STORE,Local Grocery Store,localstore@okicici,DEBIT,1578.76,0,16921.24,Groceries,UPI,SUCCESS,342319992484\n"
        "TXN000001,01-09-2026,09:40:00,2026-09-01 09:40:00,SALARY CREDIT - MONTHLY PAYROLL,ABC Technologies Pvt Ltd,ABCTECH@hdfcbank,CREDIT,0,45000,61884.47,Salary,NEFT,SUCCESS,126247967103\n"
        "TXN000010,04-09-2026,10:59:24,2026-09-04 10:59:24,UPI PAYMENT TO RAJU PAN STALL,Raju Pan Stall,rajupan@okpaytm,DEBIT,243.06,0,51234.50,Food,UPI,SUCCESS,790757033266\n"
        "TXN000149,14-09-2026,19:12:00,2026-09-14 19:12:00,UPI PAYMENT ATTEMPT - AIRTEL,Airtel,airtelpayments@upi,DEBIT,0,0,36220.42,Bills,UPI,FAILED,970433915604\n"
        "TXN000044,25-09-2026,17:10:00,2026-09-25 17:10:00,UPI TRANSFER TO ELECTRICIAN,Electrician,electrician@upi,DEBIT,979.7,0,14614.21,Home,UPI,SUCCESS,188080452706\n"
        "Field,Value\n"
        "Period,01-Sep-2026 to 30-Nov-2026\n"
        "Currency,INR\n"
    ).encode("utf-8")

    with TestClient(app) as client:
        res = client.post(
            "/api/auth/login",
            json={"email": "user@finai.local", "password": "user123"},
        )
        headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
        client.delete("/api/transactions/reset/all", headers=headers)

        up = client.post(
            "/api/transactions/upload",
            headers=headers,
            files={"file": ("bank_stmt.csv", io.BytesIO(bank_csv), "text/csv")},
        )
        assert up.status_code == 200
        body = up.json()
        # 4 valid rows (FAILED 0-amount row + footer rows are cleanly skipped)
        assert body["total_processed"] == 4
        txs = body["transactions"]
        assert txs[0]["tx_date"] == "2026-09-01"
        assert txs[0]["tx_time"] == "07:35:12"
        assert txs[0]["amount"] == 1578.76
        assert txs[1]["tx_type"] == "credit"
        assert txs[1]["amount"] == 45000.0
        assert txs[1]["category"] == "Income"
        assert txs[2]["category"] == "Fast Food"

        client.delete("/api/transactions/reset/all", headers=headers)


def test_health_and_ping_support_get_and_head():
    with TestClient(app) as client:
        for path in ("/api/health", "/api/ping"):
            assert client.get(path).status_code == 200
            assert client.head(path).status_code == 200
