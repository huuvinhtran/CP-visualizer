"""Link chia sẻ (tạo, xem, xoá bằng mã xoá) và phản hồi."""
from __future__ import annotations

import pytest
from asgi_lifespan import LifespanManager

from conftest import SAMPLE_CODE, Harness, _reset, make_settings
from cpviz_api.main import create_app
from cpviz_api.util import BASE62

pytestmark = pytest.mark.anyio


async def finished_run(h: Harness, code: str = SAMPLE_CODE) -> str:
    rid = (await h.client.post("/api/v1/runs", json={"code": code, "stdin": "1 2\n"})).json()["id"]
    w = await h.fake_worker(f"w-{rid[:6]}")
    await w.complete(await w.lease_job())
    return rid


async def test_share_lifecycle(harness: Harness):
    rid = await finished_run(harness)
    r = await harness.client.post(f"/api/v1/runs/{rid}/share")
    assert r.status_code == 201, r.text
    body = r.json()
    slug, token = body["slug"], body["delete_token"]
    assert len(slug) == 10 and all(ch in BASE62 for ch in slug)
    assert len(token) >= 43 and body["url_path"] == f"/vi/s/{slug}"
    row = (await harness.sql("SELECT expires_at FROM runs WHERE id = :p0", rid))[0]
    assert row["expires_at"] is None                                  # lượt chạy được giữ
    stored = (await harness.sql("SELECT delete_token_hash FROM shares"))[0]["delete_token_hash"]
    assert stored != token and len(stored) == 64                      # chỉ lưu SHA-256

    other = harness.new_client("198.51.100.200")                      # người khác mở link
    s = await other.get(f"/api/v1/shares/{slug}")
    assert s.status_code == 200
    snap = s.json()
    assert snap["slug"] == slug and snap["run"]["code"] == SAMPLE_CODE
    assert "id" not in snap["run"]                                    # không lộ ID lượt chạy gốc
    assert snap["run"]["trace_url"] == f"/api/v1/shares/{slug}/trace"
    t = await other.get(snap["run"]["trace_url"])
    assert t.status_code == 200 and t.json()["code"] == SAMPLE_CODE
    assert "immutable" not in t.headers["cache-control"]
    # sửa và chạy lại = lượt mới (trúng cache), có thể chia sẻ thành link mới
    rerun = await other.post("/api/v1/runs", json={"code": SAMPLE_CODE, "stdin": "1 2\n"})
    assert rerun.status_code == 200 and rerun.json()["id"] != rid
    r2 = await other.post(f"/api/v1/runs/{rerun.json()['id']}/share")
    assert r2.status_code == 201 and r2.json()["slug"] != slug

    assert (await other.delete(f"/api/v1/shares/{slug}", headers={"X-Delete-Token": "sai"})).status_code == 403
    assert (await other.delete(f"/api/v1/shares/{slug}")).status_code == 403
    assert (await other.delete(f"/api/v1/shares/{slug}", headers={"X-Delete-Token": token})).status_code == 204
    assert (await other.delete(f"/api/v1/shares/{slug}", headers={"X-Delete-Token": token})).status_code == 410
    g = await other.get(f"/api/v1/shares/{slug}")
    assert g.status_code == 410 and g.json()["error"]["code"] == "share_deleted"
    assert (await other.get(f"/api/v1/shares/{slug}/trace")).status_code == 410
    # lượt chạy gốc (code, input) bị xoá theo; trace vẫn còn vì lượt chạy lại dùng chung
    assert (await harness.sql("SELECT count(*) AS n FROM runs WHERE id = :p0", rid))[0]["n"] == 0
    assert (await harness.sql("SELECT count(*) AS n FROM traces"))[0]["n"] == 1
    assert (await harness.client.get(f"/api/v1/runs/{rid}")).status_code == 404
    await other.aclose()


async def test_deleting_last_share_removes_trace(harness: Harness):
    rid = await finished_run(harness)
    body = (await harness.client.post(f"/api/v1/runs/{rid}/share")).json()
    await harness.client.delete(f"/api/v1/shares/{body['slug']}", headers={"X-Delete-Token": body["delete_token"]})
    assert (await harness.sql("SELECT count(*) AS n FROM traces"))[0]["n"] == 0


async def test_share_requires_finished_run_and_valid_slug(harness: Harness):
    rid = (await harness.client.post("/api/v1/runs", json={"code": SAMPLE_CODE})).json()["id"]
    r = await harness.client.post(f"/api/v1/runs/{rid}/share")
    assert r.status_code == 409 and r.json()["error"]["code"] == "run_not_finished"
    assert (await harness.client.post("/api/v1/runs/nope/share")).status_code == 404
    assert (await harness.client.get("/api/v1/shares/AAAAAAAAAA")).status_code == 404
    assert (await harness.client.get("/api/v1/shares/..%2F..%2Fetc")).status_code == 404
    assert (await harness.client.delete("/api/v1/shares/AAAAAAAAAA",
                                        headers={"X-Delete-Token": "x"})).status_code == 404


async def test_share_rate_limit(database):
    await _reset(database)
    app = create_app(make_settings(shares_per_day_browser=2))
    async with LifespanManager(app):
        h = Harness(app, None)
        h.client = h.new_client()
        rid = await finished_run(h)
        codes = [(await h.client.post(f"/api/v1/runs/{rid}/share")).status_code for _ in range(3)]
        assert codes == [201, 201, 429]
        await h.client.aclose()


async def test_share_last_opened_is_touched_at_most_daily(harness: Harness):
    rid = await finished_run(harness)
    slug = (await harness.client.post(f"/api/v1/runs/{rid}/share")).json()["slug"]
    await harness.sql("UPDATE shares SET last_opened_at = now() - interval '3 days'")
    await harness.client.get(f"/api/v1/shares/{slug}")
    row = (await harness.sql("SELECT now() - last_opened_at < interval '1 minute' AS fresh FROM shares"))[0]
    assert row["fresh"] is True


# ------------------------------------------------------------------ phản hồi

async def test_feedback_label_wrong_keeps_code_snapshot(harness: Harness):
    rid = await finished_run(harness)
    r = await harness.client.post("/api/v1/feedback", json={"kind": "label_wrong", "run_id": rid,
                                                            "technique_id": "dsu", "step": 2, "comment": "không có DSU"})
    assert r.status_code == 201
    row = (await harness.sql("SELECT kind, technique_id, code_snapshot, run_id FROM feedback"))[0]
    assert row["code_snapshot"] == SAMPLE_CODE and row["run_id"] == rid and row["technique_id"] == "dsu"


async def test_feedback_validation(harness: Harness):
    rid = await finished_run(harness)
    c = harness.client
    assert (await c.post("/api/v1/feedback", json={"kind": "label_wrong", "run_id": rid})).status_code == 422
    assert (await c.post("/api/v1/feedback", json={"kind": "hack", "run_id": rid})).status_code == 422
    r = await c.post("/api/v1/feedback", json={"kind": "ai_up", "run_id": rid, "explanation_id": 999})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_feedback"
    assert (await c.post("/api/v1/feedback", json={"kind": "general", "comment": "x" * 1001})).status_code == 422
    assert (await c.post("/api/v1/feedback", json={"kind": "general", "run_id": "nope"})).status_code == 404
    assert (await c.post("/api/v1/feedback", json={"kind": "general", "comment": "hay"})).status_code == 201


async def test_feedback_on_share(harness: Harness):
    rid = await finished_run(harness)
    slug = (await harness.client.post(f"/api/v1/runs/{rid}/share")).json()["slug"]
    r = await harness.client.post("/api/v1/feedback", json={"kind": "label_wrong", "share_slug": slug,
                                                            "technique_id": "segment_tree"})
    assert r.status_code == 201
    row = (await harness.sql("SELECT share_slug, run_id FROM feedback"))[0]
    assert row["share_slug"] == slug and row["run_id"] == rid
