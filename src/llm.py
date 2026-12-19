"""Thin, testable wrapper around the Anthropic Messages API (vision + forced tool use)."""
from __future__ import annotations

import inspect
import logging
import os
from dataclasses import dataclass
from typing import Any, Protocol

from .config import Settings, get_settings
from .cost import Usage
from .errors import LLMAuthError, LLMError

log = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    text: str
    tool_input: dict | None
    usage: Usage
    model: str
    stop_reason: str | None = None


class LLMClient(Protocol):
    def complete(self, *, model: str, system: str, content: list[dict], max_tokens: int,
                 temperature: float | None = None, tool: dict | None = None) -> LLMResponse: ...


class AnthropicClient:
    """Calls client.messages.create. The SDK itself retries 429/5xx/connection errors with backoff."""

    def __init__(self, api_key: str | None = None, settings: Settings | None = None, http_client: Any = None):
        import anthropic  # imported lazily so tests/offline tools don't need a key
        self._anthropic = anthropic
        s = settings or get_settings()
        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise LLMAuthError("ANTHROPIC_API_KEY is not set (copy .env.example to .env and add your key)")
        kwargs: dict[str, Any] = dict(api_key=key, timeout=s.request_timeout_s, max_retries=s.sdk_max_retries)
        if http_client is not None:
            kwargs["http_client"] = http_client
        self._client = anthropic.Anthropic(**kwargs)

    def _create_with_fallbacks(self, kwargs: dict[str, Any], model: str):
        """One retry for each known 'this model does not accept that option' rejection."""
        a = self._anthropic
        for _ in range(3):
            try:
                return self._client.messages.create(**kwargs)
            except a.BadRequestError as e:
                msg = str(e).lower()
                if "temperature" in msg and "temperature" in kwargs:
                    log.warning("Model %s rejected temperature; retrying without it", model)
                    kwargs.pop("temperature")
                elif "tool_choice" in msg and kwargs.get("tool_choice", {}).get("type") == "tool":
                    log.warning("Model %s rejected forced tool_choice; retrying with auto", model)
                    kwargs["tool_choice"] = {"type": "auto"}
                else:
                    raise
        return self._client.messages.create(**kwargs)

    def complete(self, *, model, system, content, max_tokens, temperature=None, tool=None) -> LLMResponse:
        a = self._anthropic
        kwargs: dict[str, Any] = dict(model=model, max_tokens=max_tokens, system=system,
                                      messages=[{"role": "user", "content": content}])
        if temperature is not None:
            if "temperature" in inspect.signature(self._client.messages.create).parameters:
                kwargs["temperature"] = temperature
            else:  # newer SDKs/models no longer expose sampling parameters
                log.debug("SDK has no temperature parameter; ignoring temperature=%s", temperature)
        if tool is not None:
            kwargs["tools"] = [tool]
            kwargs["tool_choice"] = {"type": "tool", "name": tool["name"]}
        try:
            resp = self._create_with_fallbacks(kwargs, model)
        except (a.AuthenticationError, a.PermissionDeniedError) as e:
            raise LLMAuthError(f"Anthropic auth failed: {e}") from e
        except a.APIError as e:
            raise LLMError(f"Anthropic API error: {e}") from e

        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        tool_input = next((dict(b.input) for b in resp.content if getattr(b, "type", "") == "tool_use"), None)
        usage = Usage(input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens)
        return LLMResponse(text=text, tool_input=tool_input, usage=usage, model=model, stop_reason=resp.stop_reason)


def make_client(settings: Settings | None = None) -> LLMClient:
    return AnthropicClient(settings=settings)
