"""ClaudeExplainer trên HTTP giả: đọc stream, đếm token, quy đổi lỗi, không lộ khoá API."""
from __future__ import annotations

import json
import logging

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient

from cpviz_api.explain.explainer import ClaudeExplainer, ExplainerError
from cpviz_api.explain.prompt import build

pytestmark = pytest.mark.anyio
KEY = "sk-ant-test-0123456789abcdef"


def _sse(events: list[tuple[str, dict]]) -> bytes:
    return "".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in events).encode()


def _ok_stream(text: str, stop: str = "end_turn") -> bytes:
    msg = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "content": [],
           "stop_reason": None, "stop_sequence": None,
           "usage": {"input_tokens": 1200, "output_tokens": 1, "cache_read_input_tokens": 700,
                     "cache_creation_input_tokens": 0}}
    return _sse([
        ("message_start", {"type": "message_start", "message": msg}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text[:5]}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text[5:]}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                           "usage": {"output_tokens": 42}}),
        ("message_stop", {"type": "message_stop"}),
    ])


def _explainer(handler) -> tuple[ClaudeExplainer, list]:
    seen: list = []

    def wrapped(request: httpx2.Request):
        seen.append(request)
        return handler(request)

    http = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(wrapped))
    return ClaudeExplainer(KEY, "claude-haiku-5-5", "medium", http_client=http), seen


def _prompt():
    return build(code="int main(){}\n", stdin="", detection=None, trace=None, meta={}, result_status="ok",
                 language="vi", max_input_tokens=30_000, max_output_tokens=1_000)


async def test_streams_text_and_reads_usage():
    ex, seen = _explainer(lambda r: httpx2.Response(200, content=_ok_stream("Xin chào [L1]."),
                                                    headers={"content-type": "text/event-stream"}))
    run = ex.start(_prompt())
    text = "".join([t async for t in run])
    assert text == "Xin chào [L1]."
    assert run.usage.input_tokens == 1200 and run.usage.output_tokens == 42 and run.usage.cache_read_tokens == 700
    body = json.loads(seen[0].content)
    assert body["model"] == "claude-haiku-5-5" and body["max_tokens"] == 1000
    assert body["thinking"] == {"type": "disabled"} and body["output_config"] == {"effort": "medium"}
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert KEY in seen[0].headers.get("x-api-key", seen[0].headers.get("authorization", ""))


async def test_refusal_is_reported():
    ex, _ = _explainer(lambda r: httpx2.Response(200, content=_ok_stream("Xin lỗi", stop="refusal"),
                                                 headers={"content-type": "text/event-stream"}))
    with pytest.raises(ExplainerError) as ei:
        [t async for t in ex.start(_prompt())]
    assert ei.value.code == "ai_refused"


def _err(status: int, etype: str, message: str, code: str | None = None):
    err = {"type": etype, "message": message}
    if code:
        err["details"] = {"error_code": code}
    return lambda r: httpx2.Response(status, json={"type": "error", "error": err})


@pytest.mark.parametrize("handler,code", [
    (_err(429, "rate_limit_error", "spend limit reached", "enforced_spend_limit_reached"), "ai_paused"),
    (_err(400, "invalid_request_error", "You have reached your specified workspace API usage limits"), "ai_paused"),
    (_err(400, "invalid_request_error", "bad request"), "ai_error"),
    (_err(529, "overloaded_error", "Overloaded"), "ai_error"),
    (_err(401, "authentication_error", "invalid x-api-key"), "ai_error"),
])
async def test_errors_map_to_stable_codes(handler, code, caplog):
    caplog.set_level(logging.DEBUG)
    ex, _ = _explainer(handler)
    with pytest.raises(ExplainerError) as ei:
        [t async for t in ex.start(_prompt())]
    assert ei.value.code == code
    assert KEY not in str(ei.value) and KEY not in caplog.text
