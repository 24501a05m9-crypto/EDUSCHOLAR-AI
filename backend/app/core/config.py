from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]

_PLACEHOLDER_SECRETS = {
    "replace-with-a-random-secret",
    "replace-with-a-strong-random-secret",
    "development-only-change-this-secret",
    "changeme",
    "secret",
}

_PLACEHOLDER_GROQ_KEYS = {
    "replace-with-groq-api-key",
    "your-groq-api-key",
    "gsk_replace_me",
    "changeme",
}


class Settings(BaseSettings):
    APP_NAME: str = "EduScholar AI"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str
    MONGODB_DB_NAME: str = "eduscholar_db"
    JWT_SECRET_KEY: str

    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Frontend & timezone
    FRONTEND_BASE_URL: str = "http://localhost:5173"
    TIMEZONE: str = "Asia/Kolkata"

    # Email notifications (SMTP)
    SMTP_ENABLED: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_FROM_NAME: str = "EduScholar AI"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    EMAIL_MAX_RETRIES: int = 3

    # Background notification scheduler
    NOTIFICATION_SCHEDULER_ENABLED: bool = True
    NOTIFICATION_SCHEDULER_INTERVAL_SECONDS: int = 60

    # Automatic scholarship collection (uses existing scheduler loop + Mongo lock)
    COLLECTION_SCHEDULER_ENABLED: bool = False
    COLLECTION_INTERVAL_MINUTES: int = 360
    COLLECTION_HTTP_TIMEOUT_SECONDS: float = 15.0
    COLLECTION_MAX_RESPONSE_BYTES: int = 5 * 1024 * 1024
    COLLECTION_RATE_LIMIT_SECONDS: float = 1.0
    COLLECTION_AUTO_PUBLISH_ENABLED: bool = False
    COLLECTION_USER_AGENT: str = "EduScholarAI-Collector/1.0 (+official-public-monitoring)"

    # Server-side rate limiting (MongoDB-backed fixed window for multi-instance safety)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_LOGIN_MAX: int = 10
    RATE_LIMIT_REGISTER_MAX: int = 5
    RATE_LIMIT_AI_CHAT_MAX: int = 20
    RATE_LIMIT_TRUST_PROXY_HEADERS: bool = False

    # AI / Groq configuration (disabled by default; no key required when AI_ENABLED=false)
    AI_ENABLED: bool = False
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    AI_TIMEOUT_SECONDS: float = 25.0
    AI_MAX_TOKENS: int = 800

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        if not value or not value.startswith(("mongodb://", "mongodb+srv://")):
            raise ValueError(
                "DATABASE_URL must be a valid MongoDB URI starting with mongodb:// or mongodb+srv://"
            )
        return value

    @field_validator("MONGODB_DB_NAME")
    @classmethod
    def validate_db_name(cls, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("MONGODB_DB_NAME must not be empty")
        return cleaned

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        if not value or len(value.strip()) < 16:
            raise ValueError("JWT_SECRET_KEY must be at least 16 characters long")
        return value

    @field_validator("ACCESS_TOKEN_EXPIRE_MINUTES", "REFRESH_TOKEN_EXPIRE_DAYS")
    @classmethod
    def validate_positive_expiry(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Token expiration values must be positive integers")
        return value

    @field_validator("AI_TIMEOUT_SECONDS")
    @classmethod
    def validate_ai_timeout(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("AI_TIMEOUT_SECONDS must be greater than 0")
        return value

    @field_validator("AI_MAX_TOKENS")
    @classmethod
    def validate_ai_max_tokens(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("AI_MAX_TOKENS must be a positive integer")
        return value

    @field_validator(
        "COLLECTION_INTERVAL_MINUTES",
        "COLLECTION_MAX_RESPONSE_BYTES",
        "RATE_LIMIT_WINDOW_SECONDS",
        "RATE_LIMIT_LOGIN_MAX",
        "RATE_LIMIT_REGISTER_MAX",
        "RATE_LIMIT_AI_CHAT_MAX",
    )
    @classmethod
    def validate_positive_collection_ints(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Collection interval, max response bytes, and rate limit values must be positive")
        return value

    @field_validator("COLLECTION_HTTP_TIMEOUT_SECONDS", "COLLECTION_RATE_LIMIT_SECONDS")
    @classmethod
    def validate_non_negative_collection_floats(cls, value: float) -> float:
        if value < 0:
            raise ValueError("Collection timeout and rate limit must be non-negative")
        return value

    @field_validator("GROQ_BASE_URL")
    @classmethod
    def validate_groq_base_url(cls, value: str) -> str:
        cleaned = (value or "").strip().rstrip("/")
        if cleaned and not cleaned.startswith(("https://", "http://")):
            raise ValueError(
                "GROQ_BASE_URL must start with https:// or http://"
            )
        return cleaned

    @field_validator("CORS_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        cleaned: list[str] = []
        for origin in origins:
            item = origin.strip().rstrip("/")
            if not item:
                continue
            if item != "*" and not item.startswith(("http://", "https://")):
                raise ValueError(
                    f"CORS origin '{item}' must start with http:// or https://"
                )
            cleaned.append(item)
        return cleaned

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.is_production:
            if self.DEBUG:
                raise ValueError("DEBUG must be false when ENVIRONMENT=production")
            if (
                len(self.JWT_SECRET_KEY.strip()) < 32
                or self.JWT_SECRET_KEY.strip().lower() in _PLACEHOLDER_SECRETS
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be a non-placeholder secret of at least 32 characters in production"
                )
            if not self.CORS_ORIGINS or "*" in self.CORS_ORIGINS:
                raise ValueError(
                    "CORS_ORIGINS must contain explicit origins and must not include '*' in production"
                )
        if self.AI_ENABLED:
            api_key = (self.GROQ_API_KEY or "").strip()
            if not api_key or api_key.lower() in _PLACEHOLDER_GROQ_KEYS:
                raise ValueError(
                    "GROQ_API_KEY must be set to a non-placeholder key when AI_ENABLED=true"
                )
            if not self.GROQ_BASE_URL:
                raise ValueError("GROQ_BASE_URL must not be empty when AI_ENABLED=true")
            if self.is_production and not self.GROQ_BASE_URL.startswith("https://"):
                raise ValueError(
                    "GROQ_BASE_URL must use https:// when ENVIRONMENT=production"
                )
            if not (self.GROQ_MODEL or "").strip():
                raise ValueError("GROQ_MODEL must not be empty when AI_ENABLED=true")
        return self


settings = Settings()
