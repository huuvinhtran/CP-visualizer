"""Việc nền của API: thu hồi lease hết hạn, dọn dữ liệu hết hạn.

Chạy trong mỗi tiến trình API (an toàn khi có nhiều tiến trình: reaper dùng SKIP LOCKED, dọn
dữ liệu giữ advisory lock nên chỉ một tiến trình làm mỗi lượt). Cũng gọi tay được:
`python -m cpviz_api cleanup`.

Thời hạn (docs/mvp-scope.md, mục Dữ liệu):
- lượt chạy không chia sẻ: xoá sau 7 ngày;
- HMAC của IP: xoá sau 30 ngày (cả ở lượt đã chia sẻ);
- link chia sẻ: xoá khi ≥ 400 ngày không ai mở (≥ 12 tháng); bia mộ của link đã xoá giữ 400 ngày;
- trace không còn lượt nào dùng: xoá;
- phản hồi "nhãn sai" (kèm code) giữ lâu dài cho model v2.
"""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select, text, update

from .context import AppContext
from .models import runs
from .queue import reap_expired
from .util import cache_key

log = logging.getLogger("cpviz_api.maintenance")

CLEANUP_LOCK = 0x63707669  # "cpvi"

CLEANUP_STEPS = [
    ("runs_expired", """
        DELETE FROM runs r WHERE r.expires_at < now() AND r.state = 'done'
          AND NOT EXISTS (SELECT 1 FROM shares s WHERE s.run_id = r.id AND s.deleted_at IS NULL)
          AND NOT EXISTS (SELECT 1 FROM runs f WHERE f.leader_id = r.id)"""),
    ("runs_stuck", """
        DELETE FROM runs r WHERE r.expires_at < now() - make_interval(days => 1) AND r.state <> 'done'
          AND NOT EXISTS (SELECT 1 FROM runs f WHERE f.leader_id = r.id)"""),
    ("ip_hmac", """
        UPDATE runs SET ip_hmac = NULL
        WHERE ip_hmac IS NOT NULL AND created_at < now() - make_interval(days => :ip_days)"""),
    ("shares_stale", """
        WITH gone AS (
            UPDATE shares SET deleted_at = now(), run_id = NULL
            WHERE deleted_at IS NULL AND last_opened_at < now() - make_interval(days => :share_days)
            RETURNING 1)
        SELECT count(*) FROM gone"""),
    ("runs_orphaned", """
        DELETE FROM runs r WHERE r.expires_at IS NULL AND r.state = 'done'
          AND NOT EXISTS (SELECT 1 FROM shares s WHERE s.run_id = r.id AND s.deleted_at IS NULL)
          AND r.finished_at < now() - make_interval(days => :run_days)"""),
    ("tombstones", """
        DELETE FROM shares WHERE deleted_at IS NOT NULL
          AND deleted_at < now() - make_interval(days => :tomb_days)"""),
    ("traces_orphaned", """
        DELETE FROM traces t WHERE NOT EXISTS (SELECT 1 FROM runs r WHERE r.trace_sha256 = t.sha256)
          AND t.created_at < now() - interval '1 hour'"""),
]


async def adopt_old_engine_runs(ctx: AppContext, limit: int = 200) -> int:
    """Lượt đang chờ được tạo dưới engine cũ (trước khi deploy) không worker nào nhận được nữa
    (lease chỉ giao lượt cùng dấu vân tay). Chuyển chúng sang engine hiện tại: tính lại khoá cache
    rồi để worker mới chạy, thay vì kẹt trong hàng đợi và làm API báo bận oan."""
    ev, tc = ctx.engine.fingerprint, ctx.settings.toolchain_id
    async with ctx.db.begin() as conn:
        rows = (await conn.execute(
            select(runs.c.id, runs.c.code, runs.c.stdin, runs.c.std)
            .where(runs.c.state == "queued", runs.c.engine_version != ev)
            .limit(limit).with_for_update(skip_locked=True))).mappings().all()
        for r in rows:
            await conn.execute(update(runs).where(runs.c.id == r["id"]).values(
                engine_version=ev, cache_key=cache_key(r["code"], r["stdin"], r["std"], ev, tc)))
    if rows:
        log.warning("chuyển %d lượt đang chờ sang engine %s", len(rows), ev)
        await ctx.hub.job_available()
    return len(rows)


async def reap_once(ctx: AppContext) -> tuple[list[str], list[str]]:
    await adopt_old_engine_runs(ctx)
    async with ctx.db.begin() as conn:
        requeued, finished = await reap_expired(conn, max_attempts=ctx.settings.max_attempts)
    if requeued:
        await ctx.hub.job_available()
    if requeued or finished:
        await ctx.hub.run_changed(*requeued, *finished)
    return requeued, finished


async def cleanup_once(ctx: AppContext) -> dict[str, int] | None:
    """Trả số dòng bị xoá/cập nhật ở mỗi bước, hoặc None nếu tiến trình khác đang dọn."""
    s = ctx.settings
    params = dict(ip_days=s.ip_hash_ttl_days, share_days=s.share_ttl_days,
                  run_days=s.unshared_run_ttl_days, tomb_days=s.tombstone_ttl_days)
    counts: dict[str, int] = {}
    async with ctx.db.begin() as conn:
        got = (await conn.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), dict(k=CLEANUP_LOCK))).scalar()
        if not got:
            return None
        for name, sql in CLEANUP_STEPS:
            stmt = text(sql)
            used = {k: v for k, v in params.items() if f":{k}" in sql}
            res = await conn.execute(stmt, used)
            if name == "shares_stale":
                counts[name] = int(res.scalar() or 0)
            else:
                counts[name] = max(res.rowcount or 0, 0)
    if any(counts.values()):
        log.info("dọn dữ liệu: %s", counts)
    return counts


async def run_forever(ctx: AppContext) -> None:
    s = ctx.settings
    loop = asyncio.get_running_loop()
    next_cleanup = loop.time() + 30.0
    while True:
        try:
            await reap_once(ctx)
            if loop.time() >= next_cleanup:
                await cleanup_once(ctx)
                next_cleanup = loop.time() + s.cleanup_interval_s
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("việc nền lỗi")
        await asyncio.sleep(s.reaper_interval_s)
