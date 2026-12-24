"""LLM provider abstraction with local Ollama and deterministic Mock implementations."""

from collections.abc import Sequence
from dataclasses import dataclass
import ipaddress
import json
import logging
import re
from typing import Any, Literal, Protocol
from urllib.parse import urlparse

from fastapi import status
import httpx

from app.core.config import settings
from app.core.exceptions import AppException

logger = logging.getLogger(__name__)

_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
_EVIDENCE_TAG_RE = re.compile(
    r'<document_evidence\b[^>]*\bchunk_id=["\']([^"\']+)["\'][^>]*>(.*?)</document_evidence>',
    re.DOTALL,
)


class LLMUnavailableError(AppException):
    """Raised when the configured LLM runtime or model cannot be reached."""

    def __init__(self, message: str) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="MODEL_UNAVAILABLE",
            message=message,
        )


class LLMGenerationError(AppException):
    """Raised when the LLM runtime returns an error or unusable response."""

    def __init__(self, message: str) -> None:
        super().__init__(
            status_code=status.HTTP_502_BAD_GATEWAY,
            error_code="LLM_GENERATION_FAILED",
            message=message,
        )


@dataclass(frozen=True)
class LLMMessage:
    """Single message sent to an LLM chat completion provider."""

    role: Literal["system", "user", "assistant"]
    content: str

    def __post_init__(self) -> None:
        if self.role not in {"system", "user", "assistant"}:
            raise ValueError(f"Unsupported LLM message role: {self.role}")


@dataclass(frozen=True)
class LLMGenerationResult:
    """Normalized output and optional token usage returned by an LLMProvider."""

    content: str
    model_name: str
    token_usage: dict[str, int] | None = None


class LLMProvider(Protocol):
    """Abstraction decoupling RAG orchestration from specific model runtimes."""

    @property
    def model_name(self) -> str: ...

    def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: str | dict[str, Any] | None = None,
    ) -> LLMGenerationResult: ...

    def is_available(self) -> bool: ...


def validate_ollama_base_url(base_url: str, *, allow_external: bool = False) -> str:
    """Validate Ollama URL and block non-loopback external hosts by default."""
    cleaned = (base_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Invalid OLLAMA_BASE_URL: '{base_url}'")

    hostname = parsed.hostname.lower()
    if not allow_external and not _is_loopback_host(hostname):
        raise ValueError(
            "External LLM endpoints are disabled by default. "
            "Use a localhost/loopback OLLAMA_BASE_URL."
        )
    return cleaned


def _is_loopback_host(hostname: str) -> bool:
    if hostname in _LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def _extract_ollama_token_usage(payload: dict[str, Any]) -> dict[str, int] | None:
    """Extract token counts from an Ollama /api/chat response when available."""
    prompt_tokens = payload.get("prompt_eval_count")
    completion_tokens = payload.get("eval_count")

    usage: dict[str, int] = {}
    if isinstance(prompt_tokens, int) and not isinstance(prompt_tokens, bool) and prompt_tokens >= 0:
        usage["prompt_tokens"] = prompt_tokens
    if (
        isinstance(completion_tokens, int)
        and not isinstance(completion_tokens, bool)
        and completion_tokens >= 0
    ):
        usage["completion_tokens"] = completion_tokens

    if "prompt_tokens" in usage and "completion_tokens" in usage:
        usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]

    return usage or None


def _extract_ollama_error_message(response: httpx.Response) -> str:
    """Read a concise Ollama JSON error string without logging prompt data."""
    try:
        data = response.json()
        if isinstance(data, dict) and isinstance(data.get("error"), str):
            return data["error"].strip()[:200]
    except Exception:
        pass
    return f"HTTP {response.status_code}"


class OllamaProvider:
    """Local Ollama HTTP provider targeting /api/chat for 8 GB DDR4 RAM CPU execution."""

    def __init__(
        self,
        *,
        model_name: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        num_ctx: int | None = None,
        allow_external_url: bool = False,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._model_name = (model_name or settings.model_name).strip()
        if not self._model_name:
            raise ValueError("MODEL_NAME must not be empty")
        self._base_url = validate_ollama_base_url(
            base_url if base_url is not None else settings.ollama_base_url,
            allow_external=allow_external_url,
        )
        self._timeout_seconds = float(
            timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
        )
        self._temperature = float(
            temperature if temperature is not None else settings.llm_temperature
        )
        self._max_tokens = int(
            max_tokens if max_tokens is not None else settings.llm_max_tokens
        )
        self._num_ctx = int(num_ctx if num_ctx is not None else settings.llm_num_ctx)
        self._transport = transport

    @property
    def model_name(self) -> str:
        return self._model_name

    def _build_client(self, *, timeout: float) -> httpx.Client:
        kwargs: dict[str, Any] = {"timeout": timeout}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.Client(**kwargs)

    def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: str | dict[str, Any] | None = None,
    ) -> LLMGenerationResult:
        if not messages:
            raise ValueError("At least one LLMMessage is required for generation")

        effective_temperature = self._temperature if temperature is None else float(temperature)
        effective_max_tokens = self._max_tokens if max_tokens is None else int(max_tokens)

        payload: dict[str, Any] = {
            "model": self._model_name,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {
                "temperature": effective_temperature,
                "num_predict": effective_max_tokens,
                "num_ctx": self._num_ctx,
            },
        }
        if response_format is not None:
            payload["format"] = response_format

        chat_url = f"{self._base_url}/api/chat"
        try:
            with self._build_client(timeout=self._timeout_seconds) as client:
                response = client.post(chat_url, json=payload)
        except httpx.TimeoutException as exc:
            logger.warning(
                "Ollama generation timed out for model '%s' after %.1fs",
                self._model_name,
                self._timeout_seconds,
            )
            raise LLMUnavailableError(
                f"Local LLM request timed out after {self._timeout_seconds:.0f}s."
            ) from exc
        except httpx.RequestError as exc:
            logger.warning("Unable to reach Ollama at %s: %s", self._base_url, type(exc).__name__)
            raise LLMUnavailableError(
                "Local Ollama service is unavailable. Start Ollama before generating answers."
            ) from exc

        if response.status_code >= 400:
            error_detail = _extract_ollama_error_message(response)
            lower_detail = error_detail.lower()
            logger.warning(
                "Ollama returned HTTP %s for model '%s': %s",
                response.status_code,
                self._model_name,
                error_detail,
            )
            if response.status_code == status.HTTP_404_NOT_FOUND or "not found" in lower_detail:
                raise LLMUnavailableError(
                    f"Ollama model '{self._model_name}' is not installed. "
                    f"Run 'ollama pull {self._model_name}' first."
                )
            if response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
                raise LLMUnavailableError("Local Ollama service is temporarily unavailable.")
            raise LLMGenerationError(
                f"Local LLM failed with status {response.status_code}: {error_detail}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            logger.warning("Ollama returned invalid JSON for model '%s'", self._model_name)
            raise LLMGenerationError("Local LLM returned an unreadable JSON response.") from exc

        message_obj = data.get("message") if isinstance(data, dict) else None
        content = message_obj.get("content") if isinstance(message_obj, dict) else None
        if not isinstance(content, str):
            raise LLMGenerationError("Local LLM response is missing assistant message content.")

        returned_model = data.get("model")
        resolved_model = (
            returned_model if isinstance(returned_model, str) and returned_model else self._model_name
        )
        token_usage = _extract_ollama_token_usage(data)

        return LLMGenerationResult(
            content=content,
            model_name=resolved_model,
            token_usage=token_usage,
        )

    def is_available(self) -> bool:
        """Return True if the local Ollama endpoint responds to /api/tags."""
        tags_url = f"{self._base_url}/api/tags"
        probe_timeout = min(5.0, max(0.5, self._timeout_seconds))
        try:
            with self._build_client(timeout=probe_timeout) as client:
                response = client.get(tags_url)
            return response.status_code == status.HTTP_200_OK
        except httpx.HTTPError:
            return False


class MockLLMProvider:
    """Deterministic offline provider for unit/integration tests without Ollama."""

    def __init__(
        self,
        *,
        model_name: str | None = None,
        mode: Literal[
            "normal",
            "insufficient_evidence",
            "malformed_json",
            "raise_unavailable",
            "raise_generation_error",
        ] = "normal",
        fixed_response: str | None = None,
    ) -> None:
        self._model_name = (model_name or "mock-llm").strip() or "mock-llm"
        self._mode = mode
        self._fixed_response = fixed_response

    @property
    def model_name(self) -> str:
        return self._model_name

    def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: str | dict[str, Any] | None = None,
    ) -> LLMGenerationResult:
        if not messages:
            raise ValueError("At least one LLMMessage is required for generation")

        if self._mode == "raise_unavailable":
            raise LLMUnavailableError("Simulated unavailable LLM provider")
        if self._mode == "raise_generation_error":
            raise LLMGenerationError("Simulated LLM generation failure")

        prompt_chars = sum(len(m.content) for m in messages)
        prompt_tokens = max(1, prompt_chars // 4)

        if self._mode == "malformed_json":
            raw_bad = "{invalid-json-response"
            return LLMGenerationResult(
                content=raw_bad,
                model_name=self._model_name,
                token_usage={
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": 5,
                    "total_tokens": prompt_tokens + 5,
                },
            )

        if self._fixed_response is not None:
            completion_tokens = max(1, len(self._fixed_response) // 4)
            return LLMGenerationResult(
                content=self._fixed_response,
                model_name=self._model_name,
                token_usage={
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                },
            )

        if self._mode == "insufficient_evidence":
            payload = {
                "answer": "The provided documents do not contain enough evidence to answer this question.",
                "insufficient_evidence": True,
                "citations": [],
            }
            content = json.dumps(payload)
        else:
            content = self._build_deterministic_content(messages, response_format=response_format)

        completion_tokens = max(1, len(content) // 4)
        return LLMGenerationResult(
            content=content,
            model_name=self._model_name,
            token_usage={
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        )

    def _build_deterministic_content(
        self,
        messages: Sequence[LLMMessage],
        *,
        response_format: str | dict[str, Any] | None,
    ) -> str:
        combined_text = "\n".join(m.content for m in messages)
        matches = _EVIDENCE_TAG_RE.findall(combined_text)

        if matches:
            chunk_id, raw_excerpt = matches[0]
            excerpt = " ".join(raw_excerpt.split())[:240]
            if response_format is not None:
                return json.dumps(
                    {
                        "answer": f"Based on the retrieved document evidence: {excerpt}",
                        "insufficient_evidence": False,
                        "citations": [
                            {
                                "chunk_id": chunk_id.strip(),
                                "quoted_text": excerpt,
                            }
                        ],
                    }
                )
            return f"[MockLLM] Evidence ({chunk_id.strip()}): {excerpt}"

        if response_format is not None:
            return json.dumps(
                {
                    "answer": "Insufficient document evidence was provided to answer this question.",
                    "insufficient_evidence": True,
                    "citations": [],
                }
            )
        return f"[MockLLM:{self._model_name}] Deterministic response for {len(messages)} message(s)."

    def is_available(self) -> bool:
        return self._mode != "raise_unavailable"


def get_llm_provider(
    *,
    provider_name: str | None = None,
    model_name: str | None = None,
) -> LLMProvider:
    """Return the explicitly configured LLMProvider without silent fallbacks."""
    selected = (provider_name if provider_name is not None else settings.model_provider).strip().lower()
    if selected == "ollama":
        return OllamaProvider(model_name=model_name)
    if selected == "mock":
        return MockLLMProvider(model_name=model_name)
    raise ValueError(
        f"Unsupported MODEL_PROVIDER '{selected}'. Allowed values are 'ollama' and 'mock'."
    )
