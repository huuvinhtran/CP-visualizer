"""Endpoint công khai (trình duyệt), tiền tố /api/v1.

    POST   /session                 cấp cookie ẩn danh (qua Turnstile nếu bật)
    POST   /runs                    gửi code + input → 200 (trúng cache) | 202 (xếp hàng)
    GET    /runs/{id}               trạng thái + kết quả + nhãn kỹ thuật
    GET    /runs/{id}/events        SSE: trạng thái hiện tại trước, rồi từng lần đổi, tới khi xong
    GET    /runs/{id}/trace         trace.json dạng gzip (Content-Encoding: gzip, ETag)
    POST   /runs/{id}/share         tạo link chia sẻ → slug + mã xoá (chỉ hiện một lần)
    GET    /shares/{slug}           snapshot chỉ đọc của link
    GET    /shares/{slug}/trace     trace của link
    DELETE /shares/{slug}           xoá link (header X-Delete-Token) → 204, sau đó 410
    POST   /feedback                "nhãn này sai", 👍/👎 AI, báo cáo
    GET    /config                  giới hạn và tuỳ chọn cho frontend
    GET    /health                  DB, Valkey, độ sâu hàng đợi
"""
from __future__ import annotations

import gzip
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import insert, select, text
from sqlalchemy.exc import IntegrityError

from . import runs as runs_svc
from . import shares as shares_svc
from .context import AppContext, get_ctx
from .errors import ApiError
from .explain.votes import admit_vote
from .identity import client_ip, ip_hmac, new_browser_cookie, read_browser_id, set_browser_cookie
from .models import FEEDBACK_KINDS, feedback, traces

router = APIRouter(prefix="/api/v1")

Ctx = Annotated[AppContext, Depends(get_ctx)]


class RunCreate(BaseModel):
    code: str = Field(max_length=200_000)
    stdin: str = Field(default="", max_length=200_000)
    std: str | None = Field(default=None, max_length=16)
    turnstile_token: str | None = Field(default=None, max_length=2048)


class SessionCreate(BaseModel):
    turnstile_token: str | None = Field(default=None, max_length=2048)


class FeedbackCreate(BaseModel):
    kind: Literal[FEEDBACK_KINDS]  # type: ignore[valid-type]
    run_id: str | None = Field(default=None, max_length=64)
    share_slug: str | None = Field(default=None, max_length=32)
    technique_id: str | None = Field(default=None, max_length=64)
    step: int | None = Field(default=None, ge=0, le=1_000_000)
    explanation_id: int | None = Field(default=None, ge=1)
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _no_nul(self) -> "FeedbackCreate":
        for v in (self.run_id, self.share_slug, self.technique_id, self.comment):
            if v and "\x00" in v:
                raise ValueError("không được chứa ký tự NUL")
        return self


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


async def _browser(ctx: AppContext, request: Request, response: Response) -> str:
    """ID trình duyệt từ cookie; chưa có thì cấp mới (khi Turnstile tắt) hoặc báo cần phiên."""
    bid = read_browser_id(ctx.settings, request)
    if bid:
        return bid
    if ctx.turnstile.enabled:
        raise ApiError(401, "session_required", "Cần xác nhận bạn là người trước khi chạy code",
                       turnstile_site_key=ctx.settings.turnstile_site_key)
    bid, value = new_browser_cookie(ctx.settings)
    set_browser_cookie(ctx.settings, response, value)
    return bid


# ------------------------------------------------------------------ phiên

@router.post("/session")
async def create_session(body: SessionCreate, request: Request, response: Response, ctx: Ctx):
    _no_store(response)
    ip_h = ip_hmac(ctx.settings, client_ip(ctx.settings, request))
    hit = await ctx.limiter.hit("session_ip", ip_h, ctx.settings.sessions_per_hour_ip, 3600)
    if not hit.allowed:
        raise ApiError(429, "rate_limited", "Quá nhiều yêu cầu, hãy thử lại sau",
                       headers={"Retry-After": str(hit.retry_after)})
    if read_browser_id(ctx.settings, request):
        return {"ok": True, "new": False}
    if not await ctx.turnstile.verify(body.turnstile_token):
        raise ApiError(403, "turnstile_failed", "Xác nhận không thành công, hãy thử lại")
    _bid, value = new_browser_cookie(ctx.settings)
    set_browser_cookie(ctx.settings, response, value)
    return {"ok": True, "new": True}


# ------------------------------------------------------------------ lượt chạy

def _trace_url(run_id: str) -> str:
    return f"/api/v1/runs/{run_id}/trace"


@router.post("/runs")
async def create_run(body: RunCreate, request: Request, response: Response, ctx: Ctx):
    _no_store(response)
    bid = await _browser(ctx, request, response)
    ip_h = ip_hmac(ctx.settings, client_ip(ctx.settings, request))
    status, run_id, state = await runs_svc.create_run(
        ctx, code=body.code, stdin=body.stdin, std=body.std, browser_id=bid, ip_hmac=ip_h,
        turnstile_token=body.turnstile_token)
    response.status_code = status
    response.headers["Location"] = f"/api/v1/runs/{run_id}"
    return {"id": run_id, "state": state, "cached": status == 200,
            "events_url": f"/api/v1/runs/{run_id}/events", "url": f"/api/v1/runs/{run_id}"}


async def _run_or_404(run_id: str, ctx: Ctx):
    async with ctx.db.connect() as conn:
        row = await runs_svc.load_run(conn, run_id)
        if row is None:
            raise ApiError(404, "run_not_found", "Không tìm thấy lượt chạy (có thể đã hết hạn)")
        pos = await runs_svc.queue_position(conn, row)
    return row, pos


@router.get("/runs/{run_id}")
async def get_run(run_id: str, response: Response, ctx: Ctx):
    _no_store(response)
    row, pos = await _run_or_404(run_id, ctx)
    return runs_svc.run_view(row, trace_url=_trace_url(run_id), position=pos)


class _SseSlot:
    """Đếm kết nối SSE đang mở của tiến trình (mỗi kết nối giữ một task)."""

    def __init__(self, ctx: AppContext) -> None:
        self.ctx = ctx

    def __enter__(self):
        self.ctx.sse_connections += 1
        return self

    def __exit__(self, *exc):
        self.ctx.sse_connections -= 1


async def _sse_run(run_id: str, ctx: Ctx):
    """Chạy TRƯỚC khi stream bắt đầu, nên 404/503 trả về như response thường."""
    if ctx.sse_connections >= ctx.settings.sse_max_connections:
        raise ApiError(503, "too_many_streams", "Máy chủ đang bận, hãy hỏi lại trạng thái sau",
                       headers={"Retry-After": "5"})
    row, _pos = await _run_or_404(run_id, ctx)
    return row


@router.get("/runs/{run_id}/events", response_class=EventSourceResponse)
async def run_events(run_id: str, ctx: Ctx, _row: Annotated[dict, Depends(_sse_run)]):
    """Phát `state` (queued/running/done) mỗi khi đổi. Sự kiện đầu tiên luôn là trạng thái hiện
    tại trong DB, nên không lỡ sự kiện "done" bắn ra trước khi trình duyệt kịp kết nối. Đóng sau
    sự kiện done, hoặc phát `timeout` sau sse_max_seconds (trình duyệt chuyển sang hỏi định kỳ
    GET /runs/{id})."""
    s = ctx.settings
    with _SseSlot(ctx):
        deadline = time.monotonic() + s.sse_max_seconds
        last = None
        seq = 0
        while True:
            snap = await runs_svc.snapshot(ctx, run_id)
            if snap is None:
                yield ServerSentEvent(event="gone", data={"id": run_id})
                return
            key = (snap["state"], snap["queue_position"])
            if key != last:
                seq += 1
                last = key
                yield ServerSentEvent(event=snap["state"], data=snap, id=str(seq), retry=2000)
            if snap["state"] == "done":
                return
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                yield ServerSentEvent(event="timeout", data={"id": run_id, "poll_url": f"/api/v1/runs/{run_id}"})
                return
            await ctx.hub.wait_run(run_id, min(s.sse_poll_s, remaining))


async def _serve_trace(ctx: AppContext, sha: str, request: Request, cache_control: str) -> Response:
    etag = f'"{sha[:32]}"'
    headers = {"ETag": etag, "Cache-Control": cache_control, "Vary": "Accept-Encoding",
               "X-Content-Type-Options": "nosniff"}
    if etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    async with ctx.db.connect() as conn:
        gz = (await conn.execute(select(traces.c.gz).where(traces.c.sha256 == sha))).scalar()
    if gz is None:
        raise ApiError(404, "trace_not_found", "Không tìm thấy trace")
    if "gzip" in request.headers.get("accept-encoding", "").lower():
        headers["Content-Encoding"] = "gzip"
        return Response(content=bytes(gz), media_type="application/json", headers=headers)
    return Response(content=gzip.decompress(gz), media_type="application/json", headers=headers)


@router.get("/runs/{run_id}/trace")
async def get_run_trace(run_id: str, request: Request, ctx: Ctx):
    row, _ = await _run_or_404(run_id, ctx)
    if not row["trace_sha256"]:
        raise ApiError(404, "trace_not_found", "Lượt chạy này không có trace")
    # trace của một lượt chạy không bao giờ đổi
    return await _serve_trace(ctx, row["trace_sha256"], request, "private, max-age=604800, immutable")


# ------------------------------------------------------------------ chia sẻ

@router.post("/runs/{run_id}/share", status_code=201)
async def share_run(run_id: str, request: Request, response: Response, ctx: Ctx):
    _no_store(response)
    if await ctx.read_only():
        raise ApiError(503, "read_only", "Hệ thống đang ở chế độ chỉ xem")
    bid = await _browser(ctx, request, response)
    hit = await ctx.limiter.hit("shares_browser", bid, ctx.settings.shares_per_day_browser, 86400)
    if not hit.allowed:
        raise ApiError(429, "rate_limited", f"Bạn đã tạo {ctx.settings.shares_per_day_browser} link hôm nay",
                       headers={"Retry-After": str(hit.retry_after)}, retry_after=hit.retry_after)
    slug, token = await shares_svc.create_share(ctx.db, run_id)
    return {"slug": slug, "delete_token": token, "url_path": f"/vi/s/{slug}",
            "api_url": f"/api/v1/shares/{slug}"}


@router.get("/shares/{slug}")
async def get_share(slug: str, response: Response, ctx: Ctx):
    sh, row = await shares_svc.open_share(ctx.db, slug)
    response.headers["Cache-Control"] = "no-cache"
    view = runs_svc.run_view(row, trace_url=f"/api/v1/shares/{slug}/trace")
    view.pop("expires_at", None)
    view.pop("id", None)  # ID lượt chạy là "khoá" riêng của người tạo; link chỉ lộ slug
    return {"slug": slug, "created_at": sh["created_at"].isoformat(), "run": view}


@router.get("/shares/{slug}/trace")
async def get_share_trace(slug: str, request: Request, ctx: Ctx):
    _sh, row = await shares_svc.open_share(ctx.db, slug, touch=False)
    if not row["trace_sha256"]:
        raise ApiError(404, "trace_not_found", "Lượt chạy này không có trace")
    # không đặt immutable 1 năm: link xoá được, bản cache cũ không nên sống lâu
    return await _serve_trace(ctx, row["trace_sha256"], request, "public, max-age=3600")


@router.delete("/shares/{slug}", status_code=204)
async def delete_share(slug: str, ctx: Ctx,
                       x_delete_token: Annotated[str | None, Header(max_length=200)] = None):
    await shares_svc.delete_share(ctx.db, slug, x_delete_token)
    return Response(status_code=204)


# ------------------------------------------------------------------ phản hồi

@router.post("/feedback", status_code=201)
async def create_feedback(body: FeedbackCreate, request: Request, response: Response, ctx: Ctx):
    _no_store(response)
    bid = await _browser(ctx, request, response)
    hit = await ctx.limiter.hit("feedback_browser", bid, ctx.settings.feedback_per_hour_browser, 3600)
    if not hit.allowed:
        raise ApiError(429, "rate_limited", "Bạn gửi phản hồi quá nhanh, hãy thử lại sau",
                       headers={"Retry-After": str(hit.retry_after)})
    row = None
    if body.share_slug:
        _sh, row = await shares_svc.open_share(ctx.db, body.share_slug, touch=False)
    elif body.run_id:
        async with ctx.db.connect() as conn:
            row = await runs_svc.load_run(conn, body.run_id)
        if row is None:
            raise ApiError(404, "run_not_found", "Không tìm thấy lượt chạy")
    code_snapshot = None
    if body.kind == "label_wrong":
        if row is None or not body.technique_id:
            raise ApiError(422, "invalid_feedback", "Phản hồi 'nhãn sai' cần lượt chạy và kỹ thuật")
        code_snapshot = row["code"]  # giữ lâu dài làm dữ liệu cho model v2 (docs/mvp-scope.md)
    await admit_vote(ctx, bid, body.kind, body.explanation_id)
    try:
        async with ctx.db.begin() as conn:
            fid = (await conn.execute(insert(feedback).values(
                run_id=row["id"] if row is not None else None, share_slug=body.share_slug, kind=body.kind,
                technique_id=body.technique_id, step=body.step, explanation_id=body.explanation_id,
                comment=body.comment, code_snapshot=code_snapshot).returning(feedback.c.id))).scalar()
    except IntegrityError as e:  # explanation_id không tồn tại
        raise ApiError(422, "invalid_feedback", "Phản hồi trỏ tới lời giải thích không tồn tại") from e
    return {"id": fid}


# ------------------------------------------------------------------ thông tin

@router.get("/config")
async def get_config(response: Response, ctx: Ctx):
    s = ctx.settings
    response.headers["Cache-Control"] = "public, max-age=60"
    return {
        "max_code_bytes": s.max_code_bytes, "max_stdin_bytes": s.max_stdin_bytes,
        "max_steps": s.max_steps, "std_options": list(s.std_options), "default_std": s.default_std,
        "runs_per_hour": s.runs_per_hour_browser, "shares_per_day": s.shares_per_day_browser,
        "read_only": await ctx.read_only(),
        "turnstile_site_key": s.turnstile_site_key if ctx.turnstile.enabled else None,
        "engine_version": ctx.engine.fingerprint,
        "unshared_run_ttl_days": s.unshared_run_ttl_days,
        "ai_enabled": ctx.explainer is not None,
        "ai_per_day": s.ai_per_browser_daily,
    }


@router.get("/health")
async def health(response: Response, ctx: Ctx):
    _no_store(response)
    db_ok, vk_ok, depth = False, False, None
    try:
        async with ctx.db.connect() as conn:
            await conn.execute(text("SELECT 1"))
            depth = await runs_svc.queue_depth(conn)
        db_ok = True
    except Exception:  # noqa: BLE001
        pass
    try:
        vk_ok = bool(await ctx.valkey.ping())
    except Exception:  # noqa: BLE001
        pass
    ok = db_ok  # Valkey hỏng vẫn chạy được (rate limit dùng bộ nhớ)
    response.status_code = 200 if ok else 503
    return {"status": "ok" if ok else "degraded", "db": db_ok, "valkey": vk_ok, "queue_depth": depth,
            "read_only": await ctx.read_only() if db_ok else None}
