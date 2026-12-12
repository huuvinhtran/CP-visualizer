"""Endpoint giải thích AI (bước 6, specs/006-ai-explanation/).

    POST /api/v1/runs/{run_id}/explain     {language}  → SSE
    POST /api/v1/shares/{slug}/explain     {language}  → SSE (dùng chung cache với lượt gốc)

Kiểm tra (bật AI, lượt chạy đã xong, phiên trình duyệt, trần lượt và chi phí) làm trước khi
stream nên lỗi trả về như JSON thường. Sự kiện SSE:
    paragraph {text}                              một đoạn đã kiểm tra trích dẫn
    done      {id, explanation, cited_lines, cited_lines_ok, model, language, cached}
    error     {code, message}                     ai_paused | ai_refused | ai_error | ai_empty
Việc gọi model chạy trong task riêng: trình duyệt ngắt giữa chừng thì kết quả vẫn được lưu cache
(tiền đã tốn)."""
from __future__ import annotations

import asyncio
import gzip
import json
import logging
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel
from sqlalchemy import select

from .. import runs as runs_svc
from .. import shares as shares_svc
from ..context import AppContext, get_ctx
from ..errors import ApiError
from ..identity import read_browser_id
from ..models import traces
from . import prompt as prompt_mod
from . import store
from .budget import Budget
from .citations import Checker, ParagraphSplitter
from .explainer import PRICING, ExplainerError, Pricing

log = logging.getLogger("cpviz_api.explain")
router = APIRouter(prefix="/api/v1")
Ctx = Annotated[AppContext, Depends(get_ctx)]

MESSAGES = {
    "ai_paused": "Giải thích AI tạm dừng tới hết ngày",
    "ai_refused": "AI từ chối giải thích đoạn code này",
    "ai_error": "AI đang gặp sự cố, hãy thử lại sau",
    "ai_empty": "Không tạo được lời giải thích đáng tin cậy cho lần chạy này",
}


class ExplainBody(BaseModel):
    language: Literal["vi", "en"] = "vi"


class _Job:
    def __init__(self, ctx: AppContext, row, body: ExplainBody, key: str, cached) -> None:
        self.ctx, self.row, self.body, self.key, self.cached = ctx, row, body, key, cached


def _check_enabled(ctx: AppContext) -> None:
    if ctx.explainer is None:
        raise ApiError(503, "ai_disabled", "Giải thích AI chưa được bật trên máy chủ này")


async def _prepare(ctx: AppContext, request: Request, row, body: ExplainBody) -> _Job:
    if row["state"] != "done":
        raise ApiError(409, "run_not_done", "Lượt chạy chưa xong")
    if not row["trace_sha256"]:
        raise ApiError(409, "no_trace", "Lượt chạy này không có kết quả để giải thích")
    bid = read_browser_id(ctx.settings, request)
    if not bid:
        raise ApiError(401, "session_required", "Cần phiên trình duyệt trước khi dùng AI")
    key = store.request_key(row["cache_key"], body.language, ctx.explainer.model)
    cached = await store.get(ctx.db, key)
    if cached is None:
        await Budget(ctx).admit(bid)
    return _Job(ctx, row, body, key, cached)


async def _run_job(run_id: str, body: ExplainBody, request: Request, ctx: Ctx) -> _Job:
    _check_enabled(ctx)
    async with ctx.db.connect() as conn:
        row = await runs_svc.load_run(conn, run_id)
    if row is None:
        raise ApiError(404, "run_not_found", "Không tìm thấy lượt chạy (có thể đã hết hạn)")
    return await _prepare(ctx, request, row, body)


async def _share_job(slug: str, body: ExplainBody, request: Request, ctx: Ctx) -> _Job:
    _check_enabled(ctx)
    _sh, row = await shares_svc.open_share(ctx.db, slug, touch=False)
    return await _prepare(ctx, request, row, body)


async def _load_trace(ctx: AppContext, sha: str | None) -> dict | None:
    if not sha:
        return None
    async with ctx.db.connect() as conn:
        gz = (await conn.execute(select(traces.c.gz).where(traces.c.sha256 == sha))).scalar()
    return json.loads(gzip.decompress(gz)) if gz is not None else None


async def _produce(job: _Job, queue: asyncio.Queue) -> None:
    """Gọi model, kiểm tra từng đoạn, đẩy sự kiện vào queue, lưu cache, trừ ngân sách."""
    ctx, row, s = job.ctx, job.row, job.ctx.settings
    started = time.monotonic()
    try:
        trace = await _load_trace(ctx, row["trace_sha256"])
        p = prompt_mod.build(code=row["code"], stdin=row["stdin"], detection=row["detection"], trace=trace,
                             meta=row["result_meta"] or {}, result_status=row["result_status"],
                             language=job.body.language, max_input_tokens=s.ai_max_input_tokens,
                             max_output_tokens=s.ai_max_output_tokens)
        if prompt_mod.estimate_tokens(p.system + p.user) > s.ai_max_input_tokens * 1.1:
            raise ExplainerError("ai_too_large")
        checker = Checker(code=row["code"], n_steps=p.n_steps)
        splitter = ParagraphSplitter()
        kept: list[str] = []
        run = ctx.explainer.start(p)
        first_ms = None

        async def emit(paragraphs: list[str]) -> None:
            nonlocal first_ms
            for para in paragraphs:
                if checker.check(para):
                    kept.append(para)
                    if first_ms is None:
                        first_ms = int((time.monotonic() - started) * 1000)
                    await queue.put(("paragraph", {"text": para}))

        try:
            async for text in run:
                await emit(splitter.feed(text))
            await emit(splitter.flush())
        finally:
            pricing: Pricing = PRICING.get(ctx.explainer.model, PRICING["claude-haiku-5-5"])
            cost = pricing.micro_usd(run.usage)
            await Budget(ctx).charge(cost)
        latency = int((time.monotonic() - started) * 1000)
        ok = checker.dropped == 0
        log.info("ai explain model=%s in=%d out=%d cache_r=%d cache_w=%d cost_uusd=%d first_ms=%s ms=%d "
                 "kept=%d dropped=%d", ctx.explainer.model, run.usage.input_tokens, run.usage.output_tokens,
                 run.usage.cache_read_tokens, run.usage.cache_write_tokens, cost, first_ms, latency,
                 len(kept), checker.dropped)
        if not kept:
            raise ExplainerError("ai_empty")
        saved = await store.put(
            ctx.db, request_key=job.key, run_cache_key=row["cache_key"], language=job.body.language,
            prompt_version=prompt_mod.PROMPT_VERSION, model=ctx.explainer.model, explanation="\n\n".join(kept),
            cited_lines=sorted(checker.cited_lines), cited_lines_ok=ok, input_tokens=run.usage.input_tokens,
            output_tokens=run.usage.output_tokens, cost_micro_usd=cost, latency_ms=latency)
        await queue.put(("done", {**store.view(saved), "cached": False}))
    except ExplainerError as e:
        if e.code == "ai_paused":
            await Budget(ctx).pause_today()
        log.warning("ai explain lỗi: %s", e)
        await queue.put(("error", {"code": e.code, "message": MESSAGES.get(e.code, MESSAGES["ai_error"])}))
    except Exception:  # noqa: BLE001
        log.exception("ai explain lỗi không lường trước")
        await queue.put(("error", {"code": "ai_error", "message": MESSAGES["ai_error"]}))
    finally:
        await queue.put(None)


async def _stream(job: _Job):
    if job.cached is not None:
        yield ServerSentEvent(event="done", data={**store.view(job.cached), "cached": True})
        return
    queue: asyncio.Queue = asyncio.Queue()
    task = asyncio.create_task(_produce(job, queue), name="cpviz-explain")
    job.ctx.background_tasks.add(task)
    task.add_done_callback(job.ctx.background_tasks.discard)
    while True:
        item = await queue.get()
        if item is None:
            return
        event, data = item
        yield ServerSentEvent(event=event, data=data)


@router.post("/runs/{run_id}/explain", response_class=EventSourceResponse)
async def explain_run(job: Annotated[_Job, Depends(_run_job)]):
    async for ev in _stream(job):
        yield ev


@router.post("/shares/{slug}/explain", response_class=EventSourceResponse)
async def explain_share(job: Annotated[_Job, Depends(_share_job)]):
    async for ev in _stream(job):
        yield ev
