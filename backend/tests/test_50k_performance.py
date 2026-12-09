import io
import time
from fastapi.testclient import TestClient

from app.main import app


def test_50k_transactions_upload_and_query_speed():
    # Generate a realistic 50,000-row CSV in memory
    templates = [
        "2026-10-01,Monthly Salary Credit - TechCorp Pvt Ltd,8500.00,credit,TechCorp",
        "2026-10-01,Monthly Apartment Rent - Oakwood Residency,1850.00,debit,Oakwood Residency",
        "2026-10-02,Starbucks Coffee & Croissant,14.50,debit,Starbucks",
        "2026-10-03,Uber Airport Ride,42.80,debit,Uber",
        "2026-10-04,McDonald's Drive Thru Meal,18.90,debit,McDonald's",
        "2026-10-05,Electricity & Power Utility Bill,145.00,debit,City Power",
        "2026-10-06,Whole Foods Market Groceries,134.20,debit,Whole Foods",
        "2026-10-07,Transfer to Rahul Sharma,200.00,debit,Rahul Sharma",
        "2026-10-08,Marriott Hotel Stay Weekend,420.00,debit,Marriott",
        "2026-10-10,POS TXN 99482 REF QWERTY,67.00,debit,UNKNOWN",
    ]
    rows = ["date,description,amount,type,merchant"]
    for i in range(50000):
        rows.append(templates[i % len(templates)])
    csv_bytes = "\n".join(rows).encode("utf-8")

    with TestClient(app) as client:
        res = client.post(
            "/api/auth/login",
            json={"email": "user@finai.local", "password": "user123"},
        )
        assert res.status_code == 200
        headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
        client.delete("/api/transactions/reset/all", headers=headers)

        t0 = time.perf_counter()
        up = client.post(
            "/api/transactions/upload",
            headers=headers,
            files={"file": ("50k_test.csv", io.BytesIO(csv_bytes), "text/csv")},
        )
        upload_sec = time.perf_counter() - t0
        assert up.status_code == 200
        up_json = up.json()
        assert up_json["total_processed"] == 50000
        assert up_json["categorised_count"] == 45000
        assert up_json["uncategorised_count"] == 5000
        assert len(up_json["transactions"]) == 200  # capped preview
        assert upload_sec < 10.0, f"50K upload too slow: {upload_sec:.2f}s"

        t1 = time.perf_counter()
        page_res = client.get(
            "/api/transactions?page=1&page_size=50&sort_order=asc", headers=headers
        )
        page_sec = time.perf_counter() - t1
        assert page_res.status_code == 200
        p_json = page_res.json()
        assert len(p_json["items"]) == 50
        assert p_json["counts"]["total"] == 50000
        assert p_json["pagination"]["total_pages"] == 1000
        assert page_sec < 1.0, f"Paginated list too slow: {page_sec:.2f}s"

        t2 = time.perf_counter()
        dash_res = client.get("/api/analytics/dashboard", headers=headers)
        dash_sec = time.perf_counter() - t2
        assert dash_res.status_code == 200
        d_json = dash_res.json()
        assert d_json["counts"]["total"] == 50000
        assert dash_sec < 2.0, f"50K analytics too slow: {dash_sec:.2f}s"

        print(
            f"\n[50K BENCHMARK] upload={upload_sec:.2f}s | page={page_sec:.3f}s | analytics={dash_sec:.3f}s"
        )

        # Clean up test user rows
        client.delete("/api/transactions/reset/all", headers=headers)
