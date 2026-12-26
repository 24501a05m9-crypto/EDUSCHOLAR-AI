import json
import logging

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.groq_client import (
    GroqAuthError,
    GroqClient,
    GroqInvalidResponseError,
    GroqProviderError,
    GroqServiceUnavailableError,
    GroqTimeoutError,
)

FAKE_TEST_KEY = "gsk_TEST_ONLY_DO_NOT_LOG_1234567890"


def _base_settings(**overrides) -> Settings:
    data = {
        "DATABASE_URL": "mongodb+srv://user:pass@cluster.example.net/?retryWrites=true",
        "MONGODB_DB_NAME": "eduscholar_test_db",
        "JWT_SECRET_KEY": "a" * 40,
        "ENVIRONMENT": "development",
        "DEBUG": True,
        "CORS_ORIGINS": ["http://localhost:5173"],
        "_env_file": None,
    }
    data.update(overrides)
    return Settings(**data)


def test_config_defaults_allow_missing_groq_key_when_disabled():
    cfg = _base_settings()
    assert cfg.AI_ENABLED is False
    assert cfg.GROQ_API_KEY == ""
    assert cfg.GROQ_BASE_URL == "https://api.groq.com/openai/v1"
    assert cfg.GROQ_MODEL == "llama-3.3-70b-versatile"
    assert cfg.AI_TIMEOUT_SECONDS == 25.0
    assert cfg.AI_MAX_TOKENS == 800


def test_config_validation_when_ai_enabled():
    with pytest.raises(ValidationError):
        _base_settings(AI_ENABLED=True, GROQ_API_KEY="")

    with pytest.raises(ValidationError):
        _base_settings(AI_ENABLED=True, GROQ_API_KEY="replace-with-groq-api-key")

    with pytest.raises(ValidationError):
        _base_settings(
            AI_ENABLED=True,
            GROQ_API_KEY=FAKE_TEST_KEY,
            GROQ_MODEL="   ",
        )

    with pytest.raises(ValidationError):
        _base_settings(
            AI_ENABLED=True,
            GROQ_API_KEY=FAKE_TEST_KEY,
            ENVIRONMENT="production",
            DEBUG=False,
            CORS_ORIGINS=["https://eduscholar.example.com"],
            GROQ_BASE_URL="http://insecure.example.com/openai/v1",
        )

    valid = _base_settings(AI_ENABLED=True, GROQ_API_KEY=FAKE_TEST_KEY)
    assert valid.AI_ENABLED is True


def test_groq_client_successful_response():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test",
                "model": "llama-3.3-70b-versatile",
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": "Verified scholarship summary.",
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 12,
                    "completion_tokens": 8,
                    "total_tokens": 20,
                },
            },
        )

    client = GroqClient(
        enabled=True,
        api_key=FAKE_TEST_KEY,
        base_url="https://api.groq.com/openai/v1",
        model="llama-3.3-70b-versatile",
        timeout_seconds=10,
        max_tokens=256,
        transport=httpx.MockTransport(handler),
    )

    result = client.chat_completion(
        [{"role": "user", "content": "Hello"}],
        temperature=0.1,
    )

    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["auth"] == f"Bearer {FAKE_TEST_KEY}"
    assert captured["body"]["model"] == "llama-3.3-70b-versatile"
    assert captured["body"]["max_tokens"] == 256
    assert captured["body"]["temperature"] == 0.1
    assert result.content == "Verified scholarship summary."
    assert result.model == "llama-3.3-70b-versatile"
    assert result.finish_reason == "stop"
    assert result.prompt_tokens == 12
    assert result.completion_tokens == 8
    assert result.total_tokens == 20
    assert FAKE_TEST_KEY not in repr(client)


def test_groq_client_missing_api_key(caplog):
    client = GroqClient(enabled=True, api_key="", transport=None)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(GroqServiceUnavailableError) as exc_info:
            client.chat_completion([{"role": "user", "content": "Hi"}])
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "ai_not_configured"


def test_groq_client_disabled():
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    client = GroqClient(
        enabled=False,
        api_key=FAKE_TEST_KEY,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(GroqServiceUnavailableError) as exc_info:
        client.chat_completion([{"role": "user", "content": "Hi"}])
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "ai_disabled"
    assert called is False


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not-json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": "   "}}]}),
        httpx.Response(200, json=["unexpected-list"]),
    ],
)
def test_groq_client_invalid_api_response(response):
    client = GroqClient(
        enabled=True,
        api_key=FAKE_TEST_KEY,
        transport=httpx.MockTransport(lambda req: response),
    )
    with pytest.raises(GroqInvalidResponseError) as exc_info:
        client.chat_completion([{"role": "user", "content": "Hi"}])
    assert exc_info.value.status_code == 502


def test_groq_client_provider_auth_failure_does_not_leak_key(caplog):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={"error": {"message": f"Invalid API Key: {FAKE_TEST_KEY}"}},
        )

    client = GroqClient(
        enabled=True,
        api_key=FAKE_TEST_KEY,
        transport=httpx.MockTransport(handler),
    )
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(GroqAuthError) as exc_info:
            client.chat_completion([{"role": "user", "content": "Hi"}])

    assert exc_info.value.status_code == 503
    assert FAKE_TEST_KEY not in str(exc_info.value)
    assert "Invalid API Key" not in str(exc_info.value)
    assert FAKE_TEST_KEY not in caplog.text


def test_groq_client_request_timeout(caplog):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out waiting for provider", request=request)

    client = GroqClient(
        enabled=True,
        api_key=FAKE_TEST_KEY,
        timeout_seconds=1.0,
        transport=httpx.MockTransport(handler),
    )
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(GroqTimeoutError) as exc_info:
            client.chat_completion([{"role": "user", "content": "Hi"}])

    assert exc_info.value.status_code == 504
    assert FAKE_TEST_KEY not in str(exc_info.value)
    assert FAKE_TEST_KEY not in caplog.text


def test_groq_client_provider_server_error_does_not_leak_details(caplog):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            500,
            text=f"Internal trace secret={FAKE_TEST_KEY}",
        )

    client = GroqClient(
        enabled=True,
        api_key=FAKE_TEST_KEY,
        transport=httpx.MockTransport(handler),
    )
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(GroqProviderError) as exc_info:
            client.chat_completion([{"role": "user", "content": "Hi"}])

    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "provider_server_error"
    assert FAKE_TEST_KEY not in str(exc_info.value)
    assert "Internal trace" not in str(exc_info.value)
    assert FAKE_TEST_KEY not in caplog.text
