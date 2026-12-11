"""Dọn dữ liệu theo thời hạn: lượt không chia sẻ 7 ngày, HMAC IP 30 ngày, link 400 ngày không mở,
trace mồ côi."""
from __future__ import annotations

import pytest

from conftest import SAMPLE_CODE, Harness
from cpviz_api import maintenance

pytestmark = pytest.mark.anyio


async def finished(h: Harness, code: str) -> str:
    rid = (await h.client.post("/api/v1/runs", json={"code": code, "stdin": "1 2\n"})).json()["id"]
    w = await h.fake_worker(f"w-{rid[:6]}")
    await w.complete(await w.lease_job())
    return rid


async def count(h: Harness, table: str, where: str = "true", *args) -> int:
    return (await h.sql(f"SELECT count(*) AS n FROM {table} WHERE {where}", *args))[0]["n"]


async def test_unshared_runs_expire_after_7_days_shared_are_kept(harness: Harness):
    old = await finished(harness, SAMPLE_CODE)
    kept = await finished(harness, SAMPLE_CODE + "// shared\n")
    fresh = await finished(harness, SAMPLE_CODE + "// fresh\n")
    await harness.client.post(f"/api/v1/runs/{kept}/share")
    await harness.sql("UPDATE runs SET created_at = now() - interval '8 days', "
                      "finished_at = now() - interval '8 days', "
                      "expires_at = CASE WHEN expires_at IS NULL THEN NULL ELSE now() - interval '1 day' END "
                      "WHERE id IN (:p0, :p1)", old, kept)
    await harness.sql("UPDATE traces SET created_at = now() - interval '2 hours'")
    counts = await maintenance.cleanup_once(harness.ctx)
    assert counts["runs_expired"] == 1 and counts["traces_orphaned"] == 1
    assert await count(harness, "runs", "id = :p0", old) == 0
    assert await count(harness, "runs", "id = :p0", kept) == 1
    assert await count(harness, "runs", "id = :p0", fresh) == 1
    assert await count(harness, "traces") == 2


async def test_ip_hmac_removed_after_30_days(harness: Harness):
    rid = await finished(harness, SAMPLE_CODE)
    await harness.client.post(f"/api/v1/runs/{rid}/share")
    assert await count(harness, "runs", "ip_hmac IS NOT NULL") == 1
    row = (await harness.sql("SELECT ip_hmac FROM runs"))[0]
    assert len(row["ip_hmac"]) == 32 and "203.0.113" not in row["ip_hmac"]   # không lưu IP thô
    await harness.sql("UPDATE runs SET created_at = now() - interval '31 days'")
    counts = await maintenance.cleanup_once(harness.ctx)
    assert counts["ip_hmac"] == 1
    assert await count(harness, "runs", "ip_hmac IS NOT NULL") == 0
    assert await count(harness, "runs") == 1   # lượt đã chia sẻ vẫn còn


async def test_share_not_opened_for_400_days_is_removed(harness: Harness):
    rid = await finished(harness, SAMPLE_CODE)
    slug = (await harness.client.post(f"/api/v1/runs/{rid}/share")).json()["slug"]
    await harness.sql("UPDATE shares SET last_opened_at = now() - interval '399 days'")
    assert (await maintenance.cleanup_once(harness.ctx))["shares_stale"] == 0
    await harness.sql("UPDATE shares SET last_opened_at = now() - interval '401 days'")
    await harness.sql("UPDATE runs SET finished_at = now() - interval '401 days'")
    counts = await maintenance.cleanup_once(harness.ctx)
    assert counts["shares_stale"] == 1 and counts["runs_orphaned"] == 1
    assert (await harness.client.get(f"/api/v1/shares/{slug}")).status_code == 410
    await harness.sql("UPDATE shares SET deleted_at = now() - interval '401 days'")
    await harness.sql("UPDATE traces SET created_at = now() - interval '2 hours'")
    counts = await maintenance.cleanup_once(harness.ctx)
    assert counts["tombstones"] == 1 and counts["traces_orphaned"] == 1
    assert (await harness.client.get(f"/api/v1/shares/{slug}")).status_code == 404


async def test_cleanup_is_exclusive_across_processes(harness: Harness):
    from sqlalchemy import text
    async with harness.ctx.db.begin() as conn:
        await conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), dict(k=maintenance.CLEANUP_LOCK))
        assert await maintenance.cleanup_once(harness.ctx) is None   # tiến trình khác đang dọn
    assert await maintenance.cleanup_once(harness.ctx) is not None


async def test_cli_cleanup_runs(harness: Harness):
    from cpviz_api.__main__ import _cleanup
    out = await _cleanup(harness.ctx.settings)
    assert out["requeued"] == 0 and out["cleanup"] is not None
