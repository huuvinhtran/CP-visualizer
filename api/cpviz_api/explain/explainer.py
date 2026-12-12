"""Model giải thích đặt sau một giao diện chung, để đổi model không phải sửa route hay giao diện.

`start(prompt)` trả về một `ExplainRun`: lặp `async for text in run` để nhận chữ, xong thì đọc
`run.usage`. Lỗi được quy về `ExplainerError` với mã ổn định cho frontend.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import AsyncIterator, Protocol

from .prompt import Prompt


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


@dataclass
class Pricing:
    """USD cho mỗi triệu token. Nguồn: bảng giá Anthropic, kiểm tra lại trước khi đổi ngân sách."""
    input: float
    output: float
    cache_read: float
    cache_write: float

    def micro_usd(self, u: Usage) -> int:
        total = (u.input_tokens * self.input + u.output_tokens * self.output
                 + u.cache_read_tokens * self.cache_read + u.cache_write_tokens * self.cache_write)
        return int(-(-total // 1))


PRICING = {
    # giá cho prompt ≤ 100K token (mình giới hạn 30K); ghi cache 5 phút = 1,25× giá vào
    "claude-haiku-5-5": Pricing(input=0.10, output=0.50, cache_read=0.01, cache_write=0.125),
    "claude-sonnet-5-5": Pricing(input=2.00, output=10.00, cache_read=0.10, cache_write=2.50),
    "fake": Pricing(input=0.0, output=0.0, cache_read=0.0, cache_write=0.0),
}


class ExplainerError(Exception):
    """code: ai_paused (hết ngân sách phía Anthropic), ai_refused, ai_error."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class ExplainRun(Protocol):
    usage: Usage
    stop_reason: str | None

    def __aiter__(self) -> AsyncIterator[str]: ...


class Explainer(Protocol):
    model: str

    def start(self, prompt: Prompt) -> ExplainRun: ...


# ------------------------------------------------------------------ Claude

class _ClaudeRun:
    def __init__(self, explainer: "ClaudeExplainer", prompt: Prompt) -> None:
        self._ex = explainer
        self._prompt = prompt
        self.usage = Usage()
        self.stop_reason: str | None = None

    async def __aiter__(self) -> AsyncIterator[str]:
        import anthropic

        ex, p = self._ex, self._prompt
        try:
            async with ex.client.messages.stream(
                model=ex.model,
                max_tokens=p.max_output_tokens,
                system=[{"type": "text", "text": p.system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": p.user}],
                # tắt suy nghĩ cho chữ đầu hiện trong vài giây; Haiku 5.5 cho phép ở effort ≤ high
                thinking={"type": "disabled"},
                output_config={"effort": ex.effort},
            ) as stream:
                async for text in stream.text_stream:
                    yield text
                msg = await stream.get_final_message()
        except anthropic.EnforcedSpendLimitReachedError as e:
            raise ExplainerError("ai_paused", "spend limit") from e
        except anthropic.BadRequestError as e:
            if _is_workspace_limit(e):
                raise ExplainerError("ai_paused", "workspace usage limit") from e
            raise ExplainerError("ai_error", f"400 {getattr(e, 'type', '')}") from e
        except anthropic.APIStatusError as e:
            # lỗi giữa stream không được SDK thử lại và luôn là lớp chung: xét mã lỗi
            if getattr(e, "error_code", None) == "enforced_spend_limit_reached":
                raise ExplainerError("ai_paused", "spend limit") from e
            raise ExplainerError("ai_error", f"{getattr(e, 'status_code', '?')} {getattr(e, 'type', '')}") from e
        except anthropic.APIConnectionError as e:
            raise ExplainerError("ai_error", "connection") from e
        u = msg.usage
        self.usage = Usage(input_tokens=u.input_tokens or 0, output_tokens=u.output_tokens or 0,
                           cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                           cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0)
        self.stop_reason = msg.stop_reason
        if msg.stop_reason == "refusal":
            raise ExplainerError("ai_refused")


def _is_workspace_limit(e) -> bool:
    body = getattr(e, "body", None)
    msg = ""
    if isinstance(body, dict):
        msg = str((body.get("error") or {}).get("message", ""))
    return "usage limit" in msg.lower()


class ClaudeExplainer:
    def __init__(self, api_key: str, model: str, effort: str = "medium", timeout_s: float = 30.0,
                 http_client=None) -> None:
        import anthropic
        self.model = model
        self.effort = effort
        kw = {"http_client": http_client} if http_client is not None else {}
        self.client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout_s, max_retries=0 if kw else 2, **kw)

    def start(self, prompt: Prompt) -> _ClaudeRun:
        return _ClaudeRun(self, prompt)

    async def aclose(self) -> None:
        await self.client.close()


# ------------------------------------------------------------------ giả lập cho test và chạy thử

@dataclass
class _FakeRun:
    chunks: list[str]
    error: ExplainerError | None
    delay_s: float
    usage: Usage = field(default_factory=Usage)
    stop_reason: str | None = None

    async def __aiter__(self) -> AsyncIterator[str]:
        import asyncio
        for c in self.chunks:
            if self.delay_s:
                await asyncio.sleep(self.delay_s)
            yield c
        if self.error is not None:
            raise self.error
        self.usage = Usage(input_tokens=1000, output_tokens=sum(len(c) for c in self.chunks) // 4)
        self.stop_reason = "end_turn"


class FakeExplainer:
    """Không gọi mạng. Mặc định viết một giải thích ngắn trích dòng 1; test đặt `script` để
    điều khiển câu trả lời, và đọc `prompts` để kiểm tra những gì đã gửi đi."""

    model = "fake"

    def __init__(self, delay_s: float = 0.0) -> None:
        self.delay_s = delay_s
        self.prompts: list[Prompt] = []
        self.script: list[str] | None = None
        self.error: ExplainerError | None = None
        self.calls = 0

    def start(self, prompt: Prompt) -> _FakeRun:
        self.calls += 1
        self.prompts.append(prompt)
        if self.script is not None:
            text = "".join(self.script)
        elif prompt.language == "en":
            text = (f"This program starts at [L1] and finishes the run in {prompt.n_steps} steps.\n\n"
                    "This is a placeholder explanation (AI is in test mode).")
        else:
            text = (f"Chương trình bắt đầu ở [L1] và chạy xong trong {prompt.n_steps} bước.\n\n"
                    "Đây là giải thích mẫu (AI đang ở chế độ thử).")
        chunks = [text[i:i + 7] for i in range(0, len(text), 7)]
        return _FakeRun(chunks, self.error, self.delay_s)


def monotonic_ms(start: float) -> int:
    return int((time.monotonic() - start) * 1000)
