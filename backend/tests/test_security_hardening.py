from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.mongodb import database
from app.main import app
from app.services.groq_client import GroqCompletionResult


def test_security_headers_csp_and_no_store_on_auth():
    client = TestClient(app)

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.headers.get("x-content-type-options") == "nosniff"
    assert root_resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert root_resp.headers.get("x-frame-options") == "DENY"
    assert "frame-ancestors 'none'" in root_resp.headers.get("content-security-policy", "")
    # HTTP request must NOT emit Strict-Transport-Security
    assert "strict-transport-security" not in {k.lower() for k in root_resp.headers.keys()}

    # HTTPS (via x-forwarded-proto) MUST emit HSTS
    https_resp = client.get("/", headers={"X-Forwarded-Proto": "https"})
    assert "max-age=31536000" in https_resp.headers.get("strict-transport-security", "")

    # Auth endpoints must send Cache-Control: no-store
    auth_resp = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert auth_resp.headers.get("cache-control") == "no-store"


def test_rate_limit_login_register_and_ai_chat():
    assert database.name == "eduscholar_test_db"
    database["rate_limits"].delete_many({})
    client = TestClient(app)
    suffix = uuid4().hex[:6]

    # 1. Register limit: allow 2, reject 3rd with 429 + Retry-After
    with patch.object(settings, "RATE_LIMIT_REGISTER_MAX", 2), \
         patch.object(settings, "RATE_LIMIT_WINDOW_SECONDS", 60):
        for i in range(2):
            r = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": f"RL User {i}",
                    "email": f"rl_reg_{suffix}_{i}@example.com",
                    "password": "StrongPassword@123",
                },
            )
            assert r.status_code == 201, r.text
        blocked = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "RL User Blocked",
                "email": f"rl_reg_{suffix}_blocked@example.com",
                "password": "StrongPassword@123",
            },
        )
        assert blocked.status_code == 429
        assert int(blocked.headers.get("retry-after", "0")) >= 1

    # 2. Login limit: allow 2, reject 3rd with 429 (use unique identifier via fresh mock IP header test)
    with patch.object(settings, "RATE_LIMIT_LOGIN_MAX", 2), \
         patch.object(settings, "RATE_LIMIT_WINDOW_SECONDS", 60), \
         patch.object(settings, "RATE_LIMIT_TRUST_PROXY_HEADERS", True):
        ip_headers = {"X-Forwarded-For": f"203.0.113.{int(suffix[:2], 16) % 250 + 1}"}
        for _ in range(2):
            r = client.post(
                "/api/v1/auth/login",
                headers=ip_headers,
                json={"email": f"rl_reg_{suffix}_0@example.com", "password": "StrongPassword@123"},
            )
            assert r.status_code == 200
        token = r.json()["access_token"]
        blocked_login = client.post(
            "/api/v1/auth/login",
            headers=ip_headers,
            json={"email": f"rl_reg_{suffix}_0@example.com", "password": "StrongPassword@123"},
        )
        assert blocked_login.status_code == 429
        assert int(blocked_login.headers.get("retry-after", "0")) >= 1

    # 3. AI Chat limit: keyed by authenticated user_id -> allow 2, reject 3rd with 429
    student_headers = {"Authorization": f"Bearer {token}"}

    class _FakeGroq:
        def chat_completion(self, messages, **kwargs):
            return GroqCompletionResult(content="ok", model="openai/gpt-oss-120b")

    with patch.object(settings, "RATE_LIMIT_AI_CHAT_MAX", 2), \
         patch.object(settings, "RATE_LIMIT_WINDOW_SECONDS", 60), \
         patch("app.services.ai_chat_service.get_groq_client", return_value=_FakeGroq()):
        for _ in range(2):
            r = client.post(
                "/api/v1/ai/chat",
                headers=student_headers,
                json={"message": "hello no evidence"},
            )
            assert r.status_code == 200
        blocked_chat = client.post(
            "/api/v1/ai/chat",
            headers=student_headers,
            json={"message": "third call should hit 429"},
        )
        assert blocked_chat.status_code == 429
        assert int(blocked_chat.headers.get("retry-after", "0")) >= 1
