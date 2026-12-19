"""Runs the REAL anthropic SDK against a mocked HTTP transport: verifies the exact request we send
(vision blocks, forced tool choice, temperature fallback) and how we parse the response."""
import json

import pytest

try:  # the Anthropic SDK moved to httpx2; use whichever one it is built on
    import httpx2 as httpx
except ImportError:  # older SDKs
    import httpx

from src.errors import LLMAuthError, LLMError
from src.llm import AnthropicClient

MSG = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5", "stop_sequence": None,
       "stop_reason": "end_turn", "usage": {"input_tokens": 11, "output_tokens": 7},
       "content": [{"type": "text", "text": "<html><body>ok</body></html>"}]}
IMG = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0KGgo="}}


import inspect

import anthropic

SDK_HAS_TEMPERATURE = "temperature" in inspect.signature(anthropic.resources.messages.Messages.create).parameters


def client_with(handler, **kw):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    from src.config import get_settings
    return AnthropicClient(api_key="sk-test", settings=get_settings(sdk_max_retries=0), http_client=http)


def test_text_request_shape_and_response_parsing():
    seen = {}

    def handler(req: httpx.Request):
        seen["body"], seen["headers"], seen["url"] = json.loads(req.content), req.headers, str(req.url)
        return httpx.Response(200, json=MSG)

    out = client_with(handler).complete(model="claude-sonnet-5-5", system="SYS", max_tokens=123, temperature=0.0,
                                        content=[{"type": "text", "text": "label"}, IMG])
    b = seen["body"]
    assert seen["url"].endswith("/v1/messages")
    auth = seen["headers"].get("x-api-key") or seen["headers"].get("authorization", "")
    assert "sk-test" in auth                       # header scheme differs between SDK versions
    assert b["model"] == "claude-sonnet-5-5" and b["max_tokens"] == 123 and b["system"] == "SYS"
    assert ("temperature" in b) == SDK_HAS_TEMPERATURE    # sent only if the installed SDK supports it
    assert b["messages"] == [{"role": "user", "content": [{"type": "text", "text": "label"}, IMG]}]
    assert "tools" not in b and "tool_choice" not in b
    assert out.text.startswith("<html>") and (out.usage.input_tokens, out.usage.output_tokens) == (11, 7)
    assert out.stop_reason == "end_turn" and out.tool_input is None


def test_forced_tool_use_request_and_tool_input_parsing():
    seen = {}
    tool = {"name": "submit_verdict", "description": "d", "input_schema": {"type": "object", "properties": {}}}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={**MSG, "stop_reason": "tool_use",
                                         "content": [{"type": "tool_use", "id": "tu_1", "name": "submit_verdict", "input": {"overall": 9}}]})

    out = client_with(handler).complete(model="m", system="s", content=[IMG], max_tokens=50, tool=tool)
    assert seen["body"]["tools"] == [tool]
    assert seen["body"]["tool_choice"] == {"type": "tool", "name": "submit_verdict"}
    assert out.tool_input == {"overall": 9}


@pytest.mark.skipif(not SDK_HAS_TEMPERATURE, reason="installed SDK has no temperature parameter")
def test_temperature_rejected_by_model_is_retried_without_it():
    bodies = []

    def handler(req):
        body = json.loads(req.content)
        bodies.append(body)
        if "temperature" in body:
            return httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error",
                                                                        "message": "`temperature` is not supported for this model"}})
        return httpx.Response(200, json=MSG)

    out = client_with(handler).complete(model="m", system="s", content=[IMG], max_tokens=5, temperature=0.0)
    assert len(bodies) == 2 and "temperature" not in bodies[1] and out.text


def test_forced_tool_choice_rejected_is_retried_with_auto():
    bodies = []
    tool = {"name": "t", "description": "d", "input_schema": {"type": "object", "properties": {}}}

    def handler(req):
        body = json.loads(req.content)
        bodies.append(body)
        if body["tool_choice"]["type"] == "tool":
            return httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error",
                                                                        "message": "tool_choice is not supported with thinking"}})
        return httpx.Response(200, json={**MSG, "stop_reason": "tool_use",
                                         "content": [{"type": "tool_use", "id": "x", "name": "t", "input": {"a": 1}}]})

    out = client_with(handler).complete(model="m", system="s", content=[IMG], max_tokens=5, tool=tool)
    assert [b["tool_choice"]["type"] for b in bodies] == ["tool", "auto"] and out.tool_input == {"a": 1}


def test_auth_failure_is_fatal_type():
    def handler(req):
        return httpx.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})
    with pytest.raises(LLMAuthError):
        client_with(handler).complete(model="m", system="s", content=[IMG], max_tokens=5)


def test_other_api_errors_are_recoverable_llm_errors():
    def handler(req):
        return httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error", "message": "image too large"}})
    with pytest.raises(LLMError) as e:
        client_with(handler).complete(model="m", system="s", content=[IMG], max_tokens=5)
    assert not isinstance(e.value, LLMAuthError)


def test_missing_key_gives_clear_error(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(LLMAuthError, match="ANTHROPIC_API_KEY"):
        AnthropicClient()
