"""Hàng đợi trên Postgres: bảng `runs` (state = queued → running → done).

- Giao việc: `UPDATE … WHERE id = (SELECT … FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING …`, chỉ
  giao lượt có cùng phiên bản engine với worker. Mỗi lần giao sinh một lease token mới (worker
  giữ bản rõ, DB chỉ giữ SHA-256); lease hết hạn sau `lease_seconds` nếu worker không gia hạn.
- Reaper: lease hết hạn → về hàng đợi; quá `max_attempts` lần → xong với `lease_expired`.
- Lượt "đi theo" (leader_id) không bao giờ được giao: khi lượt dẫn xong, kết quả được chép sang
  trong cùng transaction.
"""
from __future__ import annotations

import logging
import secrets

from sqlalchemy import text

from .util import sha256_hex

log = logging.getLogger("cpviz_api.queue")

LEASE_SQL = text("""
UPDATE runs SET state = 'running', attempts = attempts + 1, lease_token_hash = :token_hash,
       leased_until = now() + make_interval(secs => :lease_s), leased_by = :worker_id,
       started_at = coalesce(started_at, now())
WHERE id = (
    SELECT id FROM runs
    WHERE state = 'queued' AND leader_id IS NULL AND engine_version = :engine_version
    ORDER BY created_at, id
    FOR UPDATE SKIP LOCKED
    LIMIT 1)
RETURNING id, code, stdin, std, attempts
""")

HEARTBEAT_SQL = text("""
UPDATE runs SET leased_until = now() + make_interval(secs => :lease_s)
WHERE id = :id AND state = 'running' AND lease_token_hash = :token_hash
RETURNING id
""")

# Chép kết quả của lượt dẫn sang các lượt đang đi theo nó.
FOLLOWERS_SQL = text("""
UPDATE runs f SET state = 'done', cached = true, result_status = l.result_status,
       trace_status = l.trace_status, trace_sha256 = l.trace_sha256, result_meta = l.result_meta,
       cacheable = l.cacheable, toolchain = l.toolchain, started_at = coalesce(f.started_at, now()),
       finished_at = now(), leader_id = NULL
FROM runs l
WHERE l.id = :leader_id AND f.leader_id = l.id AND f.state = 'queued'
RETURNING f.id
""")

REAP_SQL = text("""
UPDATE runs SET
    state = CASE WHEN attempts >= :max_attempts THEN 'done' ELSE 'queued' END,
    result_status = CASE WHEN attempts >= :max_attempts THEN 'lease_expired' ELSE result_status END,
    finished_at = CASE WHEN attempts >= :max_attempts THEN now() ELSE finished_at END,
    lease_token_hash = NULL, leased_until = NULL, leased_by = NULL
WHERE id IN (SELECT id FROM runs WHERE state = 'running' AND leased_until < now()
             FOR UPDATE SKIP LOCKED LIMIT 500)
RETURNING id, state
""")


def new_lease_token() -> str:
    return secrets.token_urlsafe(24)


async def lease(conn, *, worker_id: int, engine_version: str, lease_s: int) -> tuple[dict, str] | None:
    token = new_lease_token()
    row = (await conn.execute(LEASE_SQL, dict(token_hash=sha256_hex(token), lease_s=lease_s,
                                              worker_id=worker_id, engine_version=engine_version))
           ).mappings().first()
    if row is None:
        return None
    return dict(row), token


async def heartbeat(conn, *, run_id: str, token: str, lease_s: int) -> bool:
    row = (await conn.execute(HEARTBEAT_SQL, dict(id=run_id, token_hash=sha256_hex(token),
                                                  lease_s=lease_s))).first()
    return row is not None


async def complete_followers(conn, leader_id: str) -> list[str]:
    return [r[0] for r in (await conn.execute(FOLLOWERS_SQL, dict(leader_id=leader_id))).all()]


async def reap_expired(conn, *, max_attempts: int) -> tuple[list[str], list[str]]:
    """(lượt về lại hàng đợi, lượt kết thúc vì hết lượt thử)."""
    rows = (await conn.execute(REAP_SQL, dict(max_attempts=max_attempts))).all()
    requeued = [r[0] for r in rows if r[1] == "queued"]
    failed = [r[0] for r in rows if r[1] == "done"]
    followers: list[str] = []
    for rid in failed:
        followers += await complete_followers(conn, rid)
    if rows:
        log.warning("reaper: %d lượt về hàng đợi, %d lượt hết lượt thử", len(requeued), len(failed))
    return requeued, failed + followers
