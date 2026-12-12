"""Endpoint nội bộ cho worker, tiền tố /internal/v1, xác thực bằng `Authorization: Bearer <token>`.

    POST /lease                        long-poll ≤ 25 s: 200 + việc | 204 không có việc | 409 sai engine
    POST /jobs/{id}/heartbeat          gia hạn lease (header X-Lease-Token) → 204 | 409
    PUT  /jobs/{id}/result             kết quả (JSON, nên gzip) → 204 | 409 lease không còn

Token worker chỉ mở được ba endpoint này; DB chỉ lưu SHA-256 nên thu hồi bằng
`python -m cpviz_api worker-token revoke <tên>`. Worker không bao giờ thấy dữ liệu của lượt chạy
khác ngoài lượt nó đang giữ.
"""
from __future__ import annotations

import datetime as dt
import hmac
import logging
import time
from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from . import queue
from .context import AppContext, get_ctx
from .errors import ApiError
from .models import runs, traces, worker_tokens
from .results import ResultRejected, decompress_capped, evaluate, gzip_trace, jsonb_safe, parse_envelope
from .util import sha256_hex

log = logging.getLogger("cpviz_api.internal")

router = APIRouter(prefix="/internal/v1")
Ctx = Annotated[AppContext, Depends(get_ctx)]

TOKEN_PREFIX = "cpvw_"


async def current_worker(ctx: Ctx, authorization: Annotated[str | None, Header(max_length=300)] = None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise ApiError(401, "worker_auth", "Thiếu token worker", headers={"WWW-Authenticate": "Bearer"})
    token = authorization[7:].strip()
    if not token.startswith(TOKEN_PREFIX):
        raise ApiError(401, "worker_auth", "Token worker không hợp lệ", headers={"WWW-Authenticate": "Bearer"})
    async with ctx.db.connect() as conn:
        w = (await conn.execute(select(worker_tokens).where(worker_tokens.c.token_hash == sha256_hex(token)))
             ).mappings().first()
    if w is None or w["revoked_at"] is not None:
        raise ApiError(401, "worker_auth", "Token worker không hợp lệ hoặc đã bị thu hồi",
                       headers={"WWW-Authenticate": "Bearer"})
    now = dt.datetime.now(dt.timezone.utc)
    if w["last_seen_at"] is None or now - w["last_seen_at"] > dt.timedelta(seconds=60):
        async with ctx.db.begin() as conn:
            await conn.execute(update(worker_tokens).where(worker_tokens.c.id == w["id"]).values(last_seen_at=now))
    return dict(w)


Worker = Annotated[dict, Depends(current_worker)]


class LeaseRequest(BaseModel):
    engine_version: str = Field(max_length=64, pattern=r"^[0-9A-Za-z._-]*$")
    toolchain: str | None = Field(default=None, max_length=200)
    wait_s: float = Field(default=20.0, ge=0, le=60)

    @field_validator("toolchain")
    @classmethod
    def _no_nul(cls, v: str | None) -> str | None:
        return v.replace("\x00", "\ufffd") if v else v


@router.post("/lease")
async def lease(body: LeaseRequest, request: Request, ctx: Ctx, worker: Worker):
    s = ctx.settings
    if body.engine_version != ctx.engine.fingerprint:
        async with ctx.db.begin() as conn:
            await conn.execute(update(worker_tokens).where(worker_tokens.c.id == worker["id"])
                               .values(last_engine_version=body.engine_version))
        raise ApiError(409, "engine_mismatch", "Engine của worker khác engine của API: hãy cập nhật ảnh worker",
                       expected=ctx.engine.fingerprint, got=body.engine_version)
    if body.toolchain != worker["last_toolchain"] or worker["last_engine_version"] != body.engine_version:
        async with ctx.db.begin() as conn:
            await conn.execute(update(worker_tokens).where(worker_tokens.c.id == worker["id"])
                               .values(last_toolchain=body.toolchain, last_engine_version=body.engine_version))
    deadline = time.monotonic() + min(body.wait_s, s.lease_wait_max_s)
    while True:
        if await request.is_disconnected():
            return Response(status_code=204)
        async with ctx.db.begin() as conn:
            got = await queue.lease(conn, worker_id=worker["id"], engine_version=body.engine_version,
                                    lease_s=s.lease_seconds)
        if got is not None:
            job, token = got
            await ctx.hub.run_changed(job["id"])
            return {"job_id": job["id"], "lease_token": token, "lease_seconds": s.lease_seconds,
                    "attempt": job["attempts"], "code": job["code"], "stdin": job["stdin"], "std": job["std"],
                    "max_steps": s.max_steps}
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return Response(status_code=204)
        await ctx.hub.wait_job(min(2.0, remaining))


def _lease_token(x_lease_token: str | None) -> str:
    if not x_lease_token:
        raise ApiError(400, "lease_token_missing", "Thiếu X-Lease-Token")
    return x_lease_token


@router.post("/jobs/{job_id}/heartbeat", status_code=204)
async def heartbeat(job_id: str, ctx: Ctx, worker: Worker,
                    x_lease_token: Annotated[str | None, Header(max_length=100)] = None):
    token = _lease_token(x_lease_token)
    async with ctx.db.begin() as conn:
        ok = await queue.heartbeat(conn, run_id=job_id, token=token, lease_s=ctx.settings.lease_seconds)
    if not ok:
        raise ApiError(409, "lease_lost", "Lease không còn hiệu lực (hết hạn hoặc đã giao cho worker khác)")
    return Response(status_code=204)


def _process(raw: bytes, code: str, stdin: str, validate):
    """Chạy trong thread: parse + kiểm tra + nén. Trả (outcome, sha, gz, toolchain, lỗi)."""
    try:
        parsed = parse_envelope(raw)
        outcome = evaluate(parsed, code=code, stdin=stdin, validate=validate)
    except ResultRejected as e:
        return None, None, None, None, str(e)
    sha = gz = None
    if outcome.trace_json is not None:
        sha, gz = gzip_trace(outcome.trace_json)
    return outcome, sha, gz, parsed.toolchain, None


async def _result_body(ctx: AppContext, request: Request) -> bytes:
    s = ctx.settings
    raw = await request.body()  # max_body_size của route chặn body nén > 16 MiB (413)
    enc = request.headers.get("content-encoding", "identity").strip().lower()
    if enc == "gzip":
        return await anyio.to_thread.run_sync(decompress_capped, raw, s.max_result_json)
    if enc != "identity":
        raise ApiError(415, "unsupported_encoding", "Chỉ nhận gzip hoặc không nén")
    if len(raw) > s.max_result_json:
        raise ApiError(413, "result_too_large", "Kết quả vượt giới hạn")
    return raw


@router.put("/jobs/{job_id}/result", status_code=204, max_body_size=16 * 1024 * 1024)
async def submit_result(job_id: str, request: Request, ctx: Ctx, worker: Worker,
                        x_lease_token: Annotated[str | None, Header(max_length=100)] = None):
    s = ctx.settings
    token = _lease_token(x_lease_token)
    token_hash = sha256_hex(token)
    async with ctx.db.connect() as conn:
        row = (await conn.execute(select(runs.c.code, runs.c.stdin, runs.c.state, runs.c.lease_token_hash,
                                         runs.c.attempts).where(runs.c.id == job_id))).mappings().first()
    if (row is None or row["state"] != "running" or not row["lease_token_hash"]
            or not hmac.compare_digest(row["lease_token_hash"], token_hash)):
        raise ApiError(409, "lease_lost", "Lease không còn hiệu lực (hết hạn hoặc đã giao cho worker khác)")

    raw = await _result_body(ctx, request)
    outcome, sha, gz, toolchain, reject = await anyio.to_thread.run_sync(
        _process, raw, row["code"], row["stdin"], ctx.engine.validate_trace)
    if reject is not None:
        log.warning("worker %s gửi kết quả bị từ chối cho %s: %s", worker["name"], job_id, reject)

    finished: list[str] = []
    requeued = False
    async with ctx.db.begin() as conn:
        cond = (runs.c.id == job_id) & (runs.c.state == "running") & (runs.c.lease_token_hash == token_hash)
        clear = dict(lease_token_hash=None, leased_until=None, leased_by=None)
        if outcome is not None and outcome.retry and row["attempts"] < s.max_attempts:
            res = await conn.execute(update(runs).where(cond).values(state="queued", **clear).returning(runs.c.id))
            requeued = True
        else:
            if gz is not None:
                await conn.execute(pg_insert(traces).values(sha256=sha, gz=gz, raw_size=len(outcome.trace_json),
                                                            gz_size=len(gz)).on_conflict_do_nothing())
            if outcome is None:
                vals = dict(result_status="invalid_trace", trace_status=None, trace_sha256=None,
                            result_meta={"reject_reason": jsonb_safe(reject[:500])}, cacheable=False)
            else:
                vals = dict(result_status=outcome.result_status, trace_status=outcome.trace_status,
                            trace_sha256=sha, result_meta=outcome.result_meta, cacheable=outcome.cacheable)
            res = await conn.execute(update(runs).where(cond).values(
                state="done", finished_at=dt.datetime.now(dt.timezone.utc), toolchain=toolchain, **vals, **clear,
            ).returning(runs.c.id))
        if res.first() is None:
            raise ApiError(409, "lease_lost", "Lease không còn hiệu lực (hết hạn hoặc đã giao cho worker khác)")
        if not requeued:
            finished = [job_id] + await queue.complete_followers(conn, job_id)
        await conn.execute(update(worker_tokens).where(worker_tokens.c.id == worker["id"]).values(
            jobs_done=worker_tokens.c.jobs_done + 1,
            invalid_results=worker_tokens.c.invalid_results + (1 if reject is not None else 0)))
    if requeued:
        await ctx.hub.job_available()
        await ctx.hub.run_changed(job_id)
    else:
        await ctx.hub.run_changed(*finished)
    return Response(status_code=204)
