"""Tạo lượt chạy và đọc trạng thái lượt chạy (phía trình duyệt).

Thứ tự kiểm tra trong POST /api/v1/runs (rẻ trước, tốn sau; không trừ lượt khi không chạy):
 1. kích thước + Unicode (code/input ≤ 64 KiB sau khi chuẩn hoá xuống dòng), chuẩn C++
 2. chế độ chỉ xem → 503
 3. trần cứng theo IP (600/giờ, tính mọi yêu cầu) → 429
 4. trúng cache (cùng code + input + chuẩn + engine + toolchain đã chạy xong) → 200, không trừ lượt
 5. trùng một lượt đang chờ/đang chạy → lượt mới "đi theo" lượt đó, không tốn worker
 6. hàng đợi ≥ 50 → 503 + Retry-After
 7. 30 lượt/giờ/trình duyệt → 429; quá 120/giờ/IP → đòi Turnstile (nếu bật) hoặc 429
 8. nhận diện kỹ thuật (tiến trình con, dùng lại kết quả của cùng code nếu có) rồi xếp hàng → 202
"""
from __future__ import annotations

import datetime as dt
import math

from sqlalchemy import func, insert, select, update

from .context import AppContext
from .errors import ApiError
from .models import runs
from .util import cache_key, new_run_id, normalize_newlines, sha256_hex, utf8_len

HOUR = 3600
DAY = 86400

# Kết quả tất định → được dùng lại cho cùng khoá cache. Không cache: quá thời gian (phụ thuộc
# tải máy), lỗi hệ thống, trace bị từ chối.
CACHEABLE_TRACE_STATUSES = {"finished", "compile_error", "runtime_error", "step_limit"}


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def validate_input(ctx: AppContext, code: str, stdin: str, std: str | None) -> tuple[str, str, str]:
    s = ctx.settings
    std = std or s.default_std
    if std not in s.std_options:
        raise ApiError(422, "invalid_std", "Chuẩn C++ không được hỗ trợ", allowed=list(s.std_options))
    code, stdin = normalize_newlines(code), normalize_newlines(stdin)
    n_code, n_in = utf8_len(code), utf8_len(stdin)
    if n_code is None or n_in is None:
        raise ApiError(422, "invalid_unicode", "Code hoặc input chứa ký tự Unicode không hợp lệ")
    if "\x00" in code:
        raise ApiError(422, "invalid_code", "Code chứa ký tự NUL")
    if "\x00" in stdin:  # Postgres không lưu được NUL trong text
        raise ApiError(422, "invalid_stdin", "Input chứa ký tự NUL (byte 0)")
    if n_code > s.max_code_bytes:
        raise ApiError(413, "code_too_large", f"Code quá {s.max_code_bytes // 1024} KiB",
                       limit=s.max_code_bytes, size=n_code)
    if n_in > s.max_stdin_bytes:
        raise ApiError(413, "stdin_too_large", f"Input quá {s.max_stdin_bytes // 1024} KiB",
                       limit=s.max_stdin_bytes, size=n_in)
    if not code.strip():
        raise ApiError(422, "empty_code", "Chưa có code")
    return code, stdin, std


async def queue_depth(conn) -> int:
    q = select(func.count()).select_from(runs).where(runs.c.state == "queued", runs.c.leader_id.is_(None))
    return int((await conn.execute(q)).scalar() or 0)


def _retry_after_busy(ctx: AppContext, depth: int) -> int:
    s = ctx.settings
    return max(5, min(120, math.ceil(depth * s.avg_job_seconds / max(1, s.worker_slots_hint))))


_COPY_RESULT_COLS = ("result_status", "trace_status", "trace_sha256", "result_meta", "cacheable",
                     "toolchain", "detection", "detection_status")


async def create_run(ctx: AppContext, *, code: str, stdin: str, std: str | None, browser_id: str,
                     ip_hmac: str, turnstile_token: str | None) -> tuple[int, str, str]:
    """Trả (mã HTTP, id lượt chạy, state)."""
    s = ctx.settings
    code, stdin, std = validate_input(ctx, code, stdin, std)

    if await ctx.read_only():
        raise ApiError(503, "read_only", "Hệ thống đang ở chế độ chỉ xem: tạm thời không chạy code mới",
                       headers={"Retry-After": "600"})

    hard = await ctx.limiter.hit("ip_hard", ip_hmac, s.runs_per_hour_ip_hard, HOUR)
    if not hard.allowed:
        raise ApiError(429, "rate_limited_ip", "Quá nhiều lượt chạy từ mạng này, hãy thử lại sau",
                       headers={"Retry-After": str(hard.retry_after)}, retry_after=hard.retry_after)

    ev = ctx.engine.fingerprint
    key = cache_key(code, stdin, std, ev, s.toolchain_id)
    code_sha = sha256_hex(code)
    run_id = new_run_id()
    expires = _now() + dt.timedelta(days=s.unshared_run_ttl_days)
    base = dict(id=run_id, code=code, stdin=stdin, std=std, code_sha256=code_sha, cache_key=key,
                engine_version=ev, expires_at=expires, ip_hmac=ip_hmac)

    async with ctx.db.begin() as conn:
        hit = (await conn.execute(
            select(*[runs.c[c] for c in _COPY_RESULT_COLS])
            .where(runs.c.cache_key == key, runs.c.state == "done", runs.c.cacheable.is_(True))
            .order_by(runs.c.finished_at.desc()).limit(1))).mappings().first()
        if hit is not None:
            now = _now()
            await conn.execute(insert(runs).values(**base, **dict(hit), state="done", cached=True,
                                                   started_at=now, finished_at=now))
            return 200, run_id, "done"
        leader = (await conn.execute(
            select(runs.c.id).where(runs.c.cache_key == key, runs.c.state.in_(("queued", "running")),
                                    runs.c.leader_id.is_(None))
            .order_by(runs.c.created_at).limit(1))).scalar()
        depth = None if leader else await queue_depth(conn)

    if depth is not None and depth >= s.max_queue:
        ra = _retry_after_busy(ctx, depth)
        raise ApiError(503, "busy", "Máy chủ đang bận, hãy thử lại sau ít phút",
                       headers={"Retry-After": str(ra)}, retry_after=ra, queue_depth=depth)

    b = await ctx.limiter.hit("runs_browser", browser_id, s.runs_per_hour_browser, HOUR)
    if not b.allowed:
        raise ApiError(429, "rate_limited", f"Bạn đã chạy {s.runs_per_hour_browser} lượt trong giờ này, "
                       "hãy thử lại sau", headers={"Retry-After": str(b.retry_after)},
                       retry_after=b.retry_after, limit=b.limit)
    soft = await ctx.limiter.hit("runs_ip", ip_hmac, s.runs_per_hour_ip_soft, HOUR)
    if not soft.allowed:
        # phòng máy chung một IP: không chặn, mà đòi chứng minh là người (Turnstile)
        if not ctx.turnstile.enabled:
            raise ApiError(429, "rate_limited_ip", "Quá nhiều lượt chạy từ mạng này, hãy thử lại sau",
                           headers={"Retry-After": str(soft.retry_after)}, retry_after=soft.retry_after)
        if not turnstile_token:
            raise ApiError(403, "turnstile_required", "Mạng của bạn chạy nhiều lượt: hãy xác nhận bạn là người")
        if not await ctx.turnstile.verify(turnstile_token):
            raise ApiError(403, "turnstile_failed", "Xác nhận không thành công, hãy thử lại")

    detection, det_status = await _detection_for(ctx, code_sha, code)

    async with ctx.db.begin() as conn:
        if leader:
            # lượt dẫn có thể vừa xong trong lúc nhận diện: nếu vậy chép luôn kết quả
            lrow = (await conn.execute(select(runs.c.state, *[runs.c[c] for c in _COPY_RESULT_COLS])
                                       .where(runs.c.id == leader).with_for_update())).mappings().first()
            if lrow is not None and lrow["state"] == "done":
                now = _now()
                vals = {c: lrow[c] for c in _COPY_RESULT_COLS}
                vals["detection"], vals["detection_status"] = detection, det_status
                await conn.execute(insert(runs).values(**base, **vals, state="done", cached=True,
                                                       started_at=now, finished_at=now))
                return 200, run_id, "done"
            if lrow is not None:
                await conn.execute(insert(runs).values(**base, state="queued", leader_id=leader,
                                                       detection=detection, detection_status=det_status))
                return 202, run_id, "queued"
        await conn.execute(insert(runs).values(**base, state="queued", detection=detection,
                                               detection_status=det_status))
    await ctx.hub.job_available()
    return 202, run_id, "queued"


async def _detection_for(ctx: AppContext, code_sha: str, code: str) -> tuple[dict | None, str]:
    async with ctx.db.connect() as conn:
        prev = (await conn.execute(
            select(runs.c.detection).where(runs.c.code_sha256 == code_sha, runs.c.detection_status == "ok",
                                           runs.c.engine_version == ctx.engine.fingerprint)
            .limit(1))).scalar()
    if prev is not None:
        return prev, "ok"
    status, res = await ctx.engine.detect(code)
    return res, status


# ------------------------------------------------------------------ đọc

async def load_run(conn, run_id: str):
    if not run_id or len(run_id) > 64:
        return None
    return (await conn.execute(select(runs).where(runs.c.id == run_id))).mappings().first()


async def queue_position(conn, row) -> int | None:
    """Vị trí trong hàng đợi (1 = sắp được chạy). Lượt đi theo lấy vị trí của lượt dẫn."""
    if row["state"] != "queued":
        return None
    target = row
    if row["leader_id"]:
        lead = (await conn.execute(select(runs.c.state, runs.c.created_at, runs.c.id)
                                   .where(runs.c.id == row["leader_id"]))).mappings().first()
        if lead is None or lead["state"] != "queued":
            return None if lead is None else 0
        target = lead
    q = select(func.count()).select_from(runs).where(
        runs.c.state == "queued", runs.c.leader_id.is_(None),
        (runs.c.created_at < target["created_at"])
        | ((runs.c.created_at == target["created_at"]) & (runs.c.id < target["id"])))
    return int((await conn.execute(q)).scalar() or 0) + 1


def _iso(t: dt.datetime | None) -> str | None:
    return t.isoformat() if t else None


PUBLIC_META_KEYS = ("error", "exit_code", "stopped_line", "steps", "stdout_truncated", "elapsed_s",
                    "program_stdout", "notes", "line_counts_top")


def run_view(row, *, trace_url: str | None, position: int | None = None, include_code: bool = True) -> dict:
    """Dữ liệu một lượt chạy cho trình duyệt. Mọi chuỗi trong đây (code, lỗi biên dịch, output)
    là dữ liệu không tin cậy: frontend chỉ hiển thị bằng text node."""
    view: dict = {
        "id": row["id"],
        "state": row["state"],
        "created_at": _iso(row["created_at"]),
        "finished_at": _iso(row["finished_at"]),
        "expires_at": _iso(row["expires_at"]),
        "std": row["std"],
        "cached": bool(row["cached"]),
        "queue_position": position,
        "result": None,
        "techniques": row["detection"],
        "detection_status": row["detection_status"],
        "trace_url": None,
    }
    if include_code:
        view["code"] = row["code"]
        view["stdin"] = row["stdin"]
    if row["state"] == "done":
        meta = row["result_meta"] or {}
        has_trace = row["trace_sha256"] is not None
        view["result"] = {
            "status": row["result_status"],
            "trace_status": row["trace_status"],
            "has_trace": has_trace,
            **{k: meta.get(k) for k in PUBLIC_META_KEYS if k in meta},
        }
        if has_trace:
            view["trace_url"] = trace_url
    return view


async def snapshot(ctx: AppContext, run_id: str) -> dict | None:
    """Trạng thái gọn cho SSE (không kèm code)."""
    async with ctx.db.connect() as conn:
        row = await load_run(conn, run_id)
        if row is None:
            return None
        pos = await queue_position(conn, row)
    v = run_view(row, trace_url=f"/api/v1/runs/{run_id}/trace", position=pos, include_code=False)
    return v
