from dataclasses import dataclass
import logging
from typing import Any

import httpx

from app.core.config import settings
from app.core import metrics
logger = logging.getLogger("eduscholar.groq")

_PLACEHOLDER_KEYS = {
    "replace-with-groq-api-key",
    "your-groq-api-key",
    "gsk_replace_me",
    "changeme",
}


class GroqServiceError(Exception):
    """Base error for controlled, student-safe Groq integration failures."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 503,
        code: str = "ai_service_error",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class GroqServiceUnavailableError(GroqServiceError):
    def __init__(
        self,
        message: str = "AI assistant service is currently unavailable.",
        *,
        code: str = "ai_service_unavailable",
    ) -> None:
        super().__init__(message, status_code=503, code=code)


class GroqAuthError(GroqServiceError):
    def __init__(
        self,
        message: str = "AI service authentication failed. Please contact the administrator.",
    ) -> None:
        super().__init__(message, status_code=503, code="provider_auth_failed")


class GroqTimeoutError(GroqServiceError):
    def __init__(
        self,
        message: str = "AI service request timed out. Please try again.",
    ) -> None:
        super().__init__(message, status_code=504, code="provider_timeout")


class GroqInvalidResponseError(GroqServiceError):
    def __init__(
        self,
        message: str = "AI service returned an unexpected response.",
    ) -> None:
        super().__init__(message, status_code=502, code="provider_invalid_response")


class GroqProviderError(GroqServiceError):
    def __init__(
        self,
        message: str = "AI service is temporarily unavailable. Please try again later.",
        *,
        status_code: int = 502,
        code: str = "provider_error",
    ) -> None:
        super().__init__(message, status_code=status_code, code=code)


@dataclass(frozen=True)
class GroqCompletionResult:
    content: str
    model: str
    finish_reason: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class GroqClient:
    """
    Reusable synchronous client for Groq's OpenAI-compatible chat completions API.

    Security notes:
    - Never logs API keys, Authorization headers, or raw provider bodies.
    - Maps provider errors into controlled, student-safe exceptions.
    """

    def __init__(
        self,
        *,
        enabled: bool | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        max_tokens: int | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.enabled = settings.AI_ENABLED if enabled is None else bool(enabled)
        raw_key = settings.GROQ_API_KEY if api_key is None else api_key
        self._api_key = (raw_key or "").strip()
        raw_base = settings.GROQ_BASE_URL if base_url is None else base_url
        self.base_url = (raw_base or "").strip().rstrip("/")
        raw_model = settings.GROQ_MODEL if model is None else model
        self.model = (raw_model or "").strip()
        self.timeout_seconds = float(
            settings.AI_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
        )
        self.max_tokens = int(
            settings.AI_MAX_TOKENS if max_tokens is None else max_tokens
        )
        self._transport = transport

    def __repr__(self) -> str:
        key_state = "configured" if self._has_valid_key() else "unset"
        return (
            f"GroqClient(enabled={self.enabled}, model={self.model!r}, "
            f"base_url={self.base_url!r}, api_key={key_state})"
        )

    def _has_valid_key(self) -> bool:
        return bool(self._api_key) and self._api_key.lower() not in _PLACEHOLDER_KEYS

    def _ensure_ready(self) -> None:
        if not self.enabled:
            raise GroqServiceUnavailableError(
                "AI features are currently disabled.",
                code="ai_disabled",
            )
        if not self._has_valid_key():
            logger.error("Groq client invoked without a valid API key configured.")
            raise GroqServiceUnavailableError(
                "AI service is not configured.",
                code="ai_not_configured",
            )
        if not self.base_url or not self.base_url.startswith(("https://", "http://")):
            logger.error("Groq client invoked with an invalid base URL configuration.")
            raise GroqServiceUnavailableError(
                "AI service is not configured.",
                code="ai_not_configured",
            )
        if not self.model:
            logger.error("Groq client invoked without a model configured.")
            raise GroqServiceUnavailableError(
                "AI service is not configured.",
                code="ai_not_configured",
            )

    def _build_timeout(self) -> httpx.Timeout:
        total = max(0.1, self.timeout_seconds)
        return httpx.Timeout(
            connect=min(5.0, total),
            read=total,
            write=min(10.0, total),
            pool=min(5.0, total),
        )

    def _parse_response(self, data: Any, fallback_model: str) -> GroqCompletionResult:
        if not isinstance(data, dict):
            raise GroqInvalidResponseError()

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise GroqInvalidResponseError()

        first = choices[0]
        if not isinstance(first, dict):
            raise GroqInvalidResponseError()

        message = first.get("message")
        if not isinstance(message, dict):
            raise GroqInvalidResponseError()

        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise GroqInvalidResponseError()

        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}

        def _opt_int(val: Any) -> int | None:
            return val if isinstance(val, int) and not isinstance(val, bool) else None

        finish_reason = first.get("finish_reason")
        if not isinstance(finish_reason, str):
            finish_reason = None

        model_name = data.get("model")
        if not isinstance(model_name, str) or not model_name.strip():
            model_name = fallback_model

        return GroqCompletionResult(
            content=content,
            model=model_name,
            finish_reason=finish_reason,
            prompt_tokens=_opt_int(usage.get("prompt_tokens")),
            completion_tokens=_opt_int(usage.get("completion_tokens")),
            total_tokens=_opt_int(usage.get("total_tokens")),
        )

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        model: str | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> GroqCompletionResult:
        """
        Execute a chat completion request against Groq's OpenAI-compatible endpoint.
        """
        self._ensure_ready()

        if not messages or not isinstance(messages, list):
            raise ValueError("messages must be a non-empty list")

        chosen_model = (model or self.model).strip()
        if not chosen_model:
            raise GroqServiceUnavailableError(
                "AI service is not configured.",
                code="ai_not_configured",
            )

        payload: dict[str, Any] = {
            "model": chosen_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": self.max_tokens if max_tokens is None else int(max_tokens),
        }
        if response_format is not None:
            payload["response_format"] = response_format

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            with httpx.Client(
                timeout=self._build_timeout(),
                transport=self._transport,
            ) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException:
            logger.warning("Groq chat completion timed out (model=%s).", chosen_model)
            raise GroqTimeoutError() from None
        except httpx.RequestError as exc:
            logger.warning(
                "Groq chat completion network error (model=%s, error_type=%s).",
                chosen_model,
                type(exc).__name__,
            )
            raise GroqProviderError(status_code=503, code="provider_unreachable") from None

        status_code = response.status_code
        if status_code in (401, 403):
            logger.error(
                "Groq provider authentication failed (status=%s, model=%s).",
                status_code,
                chosen_model,
            )
            raise GroqAuthError()
        if status_code == 429:
            logger.warning(
                "Groq provider rate limit hit (status=%s, model=%s).",
                status_code,
                chosen_model,
            )
            raise GroqProviderError(
                "AI service is busy right now. Please try again shortly.",
                status_code=503,
                code="provider_rate_limited",
            )
        if status_code >= 500:
            logger.error(
                "Groq provider server error (status=%s, model=%s).",
                status_code,
                chosen_model,
            )
            raise GroqProviderError(status_code=503, code="provider_server_error")
        if status_code >= 400:
            logger.error(
                "Groq provider rejected request (status=%s, model=%s).",
                status_code,
                chosen_model,
            )
            raise GroqProviderError(status_code=502, code="provider_request_rejected")

        try:
            data = response.json()
        except ValueError:
            logger.error(
                "Groq provider returned non-JSON payload (status=%s, model=%s).",
                status_code,
                chosen_model,
            )
            raise GroqInvalidResponseError() from None

        result = self._parse_response(data, fallback_model=chosen_model)
        metrics.LLM_TOKENS.labels("input").inc(result.prompt_tokens or 0)
        metrics.LLM_TOKENS.labels("output").inc(result.completion_tokens or 0)
        return result

def get_groq_client() -> GroqClient:
    return GroqClient()
