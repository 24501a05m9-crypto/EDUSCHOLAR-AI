import logging
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import SensitiveDataFilter, app


def _base_kwargs(**overrides):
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
    return data


def test_valid_dev_and_prod_settings():
    dev = Settings(**_base_kwargs())
    assert dev.is_production is False

    prod = Settings(
        **_base_kwargs(
            ENVIRONMENT="production",
            DEBUG=False,
            CORS_ORIGINS=["https://eduscholar.example.com"],
        )
    )
    assert prod.is_production is True
    assert prod.CORS_ORIGINS == ["https://eduscholar.example.com"]


def test_invalid_database_url_and_db_name_rejected():
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(DATABASE_URL="postgresql://user:pass@localhost/db"))

    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(MONGODB_DB_NAME="   "))


def test_invalid_jwt_and_expiry_rejected():
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(JWT_SECRET_KEY="too-short"))

    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(ACCESS_TOKEN_EXPIRE_MINUTES=0))

    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(REFRESH_TOKEN_EXPIRE_DAYS=-1))


def test_production_safeguards_enforced():
    # DEBUG=True forbidden in production
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(ENVIRONMENT="production", DEBUG=True))

    # Short JWT secret (<32 chars) forbidden in production
    with pytest.raises(ValidationError):
        Settings(
            **_base_kwargs(
                ENVIRONMENT="production",
                DEBUG=False,
                JWT_SECRET_KEY="a" * 20,
                CORS_ORIGINS=["https://eduscholar.example.com"],
            )
        )

    # Placeholder secret forbidden in production
    with pytest.raises(ValidationError):
        Settings(
            **_base_kwargs(
                ENVIRONMENT="production",
                DEBUG=False,
                JWT_SECRET_KEY="replace-with-a-strong-random-secret",
                CORS_ORIGINS=["https://eduscholar.example.com"],
            )
        )

    # Wildcard CORS forbidden in production
    with pytest.raises(ValidationError):
        Settings(
            **_base_kwargs(
                ENVIRONMENT="production",
                DEBUG=False,
                CORS_ORIGINS=["*"],
            )
        )

    # Empty CORS forbidden in production
    with pytest.raises(ValidationError):
        Settings(
            **_base_kwargs(
                ENVIRONMENT="production",
                DEBUG=False,
                CORS_ORIGINS=[],
            )
        )


def test_sensitive_data_log_filter_redacts_secrets():
    redactor = SensitiveDataFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Failed Authorization: Bearer eyJhbGciOi.abc.def key gsk_SECRETVALUE12345 connecting to mongodb+srv://admin:supersecret@cluster.mongodb.net/",
        args=(),
        exc_info=None,
    )
    assert redactor.filter(record) is True
    assert "eyJhbGciOi" not in record.msg
    assert "supersecret" not in record.msg
    assert "SECRETVALUE12345" not in record.msg
    assert "Bearer [REDACTED]" in record.msg
    assert "gsk_[REDACTED]" in record.msg
    assert "mongodb+srv://[REDACTED]@" in record.msg


def test_health_endpoint_hides_error_details_in_production():
    client = TestClient(app)
    with patch("app.main.check_mongodb_connection", side_effect=RuntimeError("mongodb+srv://user:secret@host")), \
         patch("app.main.settings.ENVIRONMENT", "production"), \
         patch("app.main.settings.DEBUG", False):
        resp = client.get("/api/v1/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "unhealthy"
    assert body["database"] == "disconnected"
    assert "error" not in body
    assert "secret" not in str(body)
    assert "RuntimeError" not in str(body)


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
@pytest.mark.parametrize("path", ["/api/v1/auth/login", "/api/v1/auth/register"])
def test_cors_preflight_allows_vite_origins(origin, path):
    client = TestClient(app)
    resp = client.options(
        path,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin
    assert resp.headers.get("access-control-allow-credentials") == "true"
    allow_methods = resp.headers.get("access-control-allow-methods", "")
    for m in ("OPTIONS", "GET", "POST", "PUT", "PATCH", "DELETE"):
        assert m in allow_methods


def test_cors_preflight_blocks_disallowed_origin():
    client = TestClient(app)
    resp = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert "access-control-allow-origin" not in resp.headers
