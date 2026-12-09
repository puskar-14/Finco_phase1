from fastapi.testclient import TestClient

import app.chatbot as chatbot_mod
from app.main import app


def _login_user(client: TestClient) -> dict:
    res = client.post(
        "/api/auth/login",
        json={"email": "user@finai.local", "password": "user123"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_chatbot_tfidf_retrieval_and_gemini_rag(monkeypatch):
    # Ensure clean env so fallback path is tested deterministically first
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    with TestClient(app) as client:
        headers = _login_user(client)
        client.delete("/api/transactions/reset/all", headers=headers)
        client.delete("/api/chat/history", headers=headers)
        up = client.post("/api/transactions/upload-sample", headers=headers)
        assert up.status_code == 200

        # Add a goal so TF-IDF also indexes SavingsGoal records
        g_res = client.post(
            "/api/goals",
            headers=headers,
            json={
                "title": "Yearly Emergency Vault",
                "target_amount": 120000.0,
                "current_amount": 15000.0,
                "period_type": "yearly",
                "funding_mode": "piggybank",
                "lock_policy": "locked",
                "currency": "₹",
            },
        )
        assert g_res.status_code == 201

        # 1. No key configured -> TF-IDF grounded fallback works cleanly without crashing
        fallback_res = client.post(
            "/api/chat/ask",
            headers=headers,
            json={
                "message": "How is my Yearly Emergency Vault goal progressing?",
                "currency": "₹",
                "model": "gemini-3.5-flash-lite",
            },
        )
        assert fallback_res.status_code == 200
        fb = fallback_res.json()
        assert fb["mode"] == "tfidf_fallback"
        assert fb["gemini_configured"] is False
        assert len(fb["retrieved_sources"]) >= 1
        assert any("Emergency Vault" in src["title"] for src in fb["retrieved_sources"])
        assert "Finco financial records" in fb["assistant_message"]["content"]
        assert "AI Settings" in fb["assistant_message"]["content"]

        # 2. Mock Google Gemini REST API -> verify deprecated model auto-falls back to gemini-3.5-flash-lite
        captured_urls = []
        captured = {}

        class DummyResponse:
            def __init__(self, status_code, body):
                self.status_code = status_code
                self._body = body

            def json(self):
                return self._body

        def fake_post(url, headers=None, payload=None):
            captured_urls.append(url)
            if "gemini-2.5-flash:" in url:
                return DummyResponse(
                    404,
                    {
                        "error": {
                            "message": "This model models/gemini-2.5-flash is no longer available to new users."
                        }
                    },
                )
            captured["url"] = url
            captured["headers"] = headers or {}
            captured["json"] = payload or {}
            return DummyResponse(
                200,
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": "Based on your TF-IDF context, your Yearly Emergency Vault has ₹15,000 of ₹1,20,000 collected."
                                    }
                                ]
                            }
                        }
                    ]
                },
            )

        monkeypatch.setattr(chatbot_mod, "_post_gemini_request", fake_post)

        gemini_res = client.post(
            "/api/chat/ask",
            headers=headers,
            json={
                "message": "Summarize my loan capacity and food spending",
                "currency": "₹",
                "model": "gemini-2.5-flash",
                "api_key": "AIzaSyDummyTestKeyForMock",
            },
        )
        assert gemini_res.status_code == 200
        gm = gemini_res.json()
        assert gm["mode"] == "gemini_tfidf_rag"
        assert gm["gemini_configured"] is True
        assert gm["model"] == "gemini-3.5-flash-lite"
        assert len(captured_urls) == 2
        source_ids = {src["id"] for src in gm["retrieved_sources"]}
        assert "category-ranking" in source_ids
        assert "overview" in source_ids
        assert "ai-score" in source_ids
        assert "Emergency Vault" in gm["assistant_message"]["content"]
        assert "gemini-3.5-flash-lite:generateContent" in captured["url"]
        assert captured["headers"].get("x-goog-api-key") == "AIzaSyDummyTestKeyForMock"
        sent_user_prompt = captured["json"]["contents"][-1]["parts"][0]["text"]
        assert "TF-IDF Retrieved Financial Context" in sent_user_prompt

        # 3. Verify persistence in history and clean deletion
        hist = client.get("/api/chat/history", headers=headers)
        assert hist.status_code == 200
        assert len(hist.json()["messages"]) == 4

        cleared = client.delete("/api/chat/history", headers=headers)
        assert cleared.status_code == 200
        assert cleared.json()["deleted_messages"] == 4
