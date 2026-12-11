"""POST/GET /api/v1/runs: kiểm tra input, cache, đi theo lượt đang chạy, hàng đợi đầy, rate limit,
chế độ chỉ xem, SSE, phục vụ trace gzip."""
from __future__ import annotations

import asyncio
import gzip
import json

import pytest
from asgi_lifespan import LifespanManager

from conftest import SAMPLE_CODE, Harness, make_settings
from cpviz_api.main import create_app

pytestmark = pytest.mark.anyio


async def post_run(client, code=SAMPLE_CODE, stdin="1 2\n", **kw):
    return await client.post("/api/v1/runs", json={"code": code, "stdin": stdin, **kw})


def program(i: int) -> str:
    return f"#include <cstdio>\nint main() {{\n    printf(\"{i}\\n\");\n}}\n"


async def test_create_run_is_queued_with_cookie_and_detection(harness: Harness):
    r = await post_run(harness.client)
    assert r.status_code == 202, r.text
    assert "cpviz_bid=v1." in r.headers["set-cookie"] and "HttpOnly" in r.headers["set-cookie"]
    body = r.json()
    assert body["state"] == "queued" and body["cached"] is False and len(body["id"]) == 22
    g = await harness.client.get(f"/api/v1/runs/{body['id']}")
    v = g.json()
    assert g.status_code == 200 and g.headers["cache-control"] == "no-store"
    assert v["state"] == "queued" and v["queue_position"] == 1 and v["result"] is None
    assert v["code"] == SAMPLE_CODE and v["stdin"] == "1 2\n" and v["std"] == "gnu++17"
    assert v["detection_status"] == "ok" and isinstance(v["techniques"]["techniques"], list)
    assert v["trace_url"] is None


async def test_unknown_run_is_404(harness: Harness):
    r = await harness.client.get("/api/v1/runs/doesnotexist")
    assert r.status_code == 404 and r.json()["error"]["code"] == "run_not_found"


async def test_size_limits_64kib(harness: Harness):
    pad = "// " + "x" * 100 + "\n"
    base = "int main() { return 0; }\n"
    code = base + pad * ((64 * 1024 - len(base)) // len(pad))
    code += "/" * (64 * 1024 - len(code.encode()))
    assert len(code.encode()) == 64 * 1024
    assert (await post_run(harness.client, code=code, stdin="")).status_code == 202
    r = await post_run(harness.client, code=code + "/", stdin="")
    assert r.status_code == 413 and r.json()["error"]["code"] == "code_too_large"
    r = await post_run(harness.client, code=base, stdin="1" * (64 * 1024 + 1))
    assert r.status_code == 413 and r.json()["error"]["code"] == "stdin_too_large"
    assert (await post_run(harness.client, code=base, stdin="1" * (64 * 1024))).status_code == 202
    # tiếng Việt: giới hạn tính theo byte UTF-8, không theo ký tự
    viet = base + "// " + "ữ" * (22 * 1024) + "\n"   # ~66 KiB byte, ~22 nghìn ký tự
    assert (await post_run(harness.client, code=viet, stdin="")).status_code == 413


async def test_body_over_256kib_is_413(harness: Harness):
    r = await harness.client.post("/api/v1/runs", content=b'{"code":"' + b"a" * 300_000 + b'"}',
                                  headers={"Content-Type": "application/json"})
    assert r.status_code == 413


async def test_invalid_unicode_std_empty(harness: Harness):
    r = await harness.client.post("/api/v1/runs", content=b'{"code": "int main(){}\\ud800", "stdin": ""}',
                                  headers={"Content-Type": "application/json"})
    # pydantic-core từ chối nửa cặp surrogate ngay khi parse; validate_input là lớp thứ hai
    assert r.status_code == 422 and r.json()["error"]["code"] in ("invalid_request", "invalid_unicode")
    r = await post_run(harness.client, std="c++98")
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_std"
    r = await post_run(harness.client, code="   \n")
    assert r.status_code == 422 and r.json()["error"]["code"] == "empty_code"
    r = await post_run(harness.client, std="gnu++20")
    assert r.status_code == 202


async def test_crlf_is_normalized_before_store_and_validate(harness: Harness):
    crlf = SAMPLE_CODE.replace("\n", "\r\n")
    r = await post_run(harness.client, code=crlf, stdin="1 2\r\n")
    run_id = r.json()["id"]
    w = await harness.fake_worker()
    job = await w.lease_job()
    assert "\r" not in job["code"] and job["stdin"] == "1 2\n"
    assert (await w.complete(job)).status_code == 204
    v = (await harness.client.get(f"/api/v1/runs/{run_id}")).json()
    assert v["result"]["status"] == "ok" and v["result"]["trace_status"] == "finished"
    # cùng code dạng LF trúng cache của bản CRLF
    r2 = await post_run(harness.client, code=SAMPLE_CODE, stdin="1 2\n")
    assert r2.status_code == 200 and r2.json()["cached"] is True


async def test_cache_hit_copies_result_and_costs_no_quota(harness: Harness, settings_factory):
    r = await post_run(harness.client)
    first = r.json()["id"]
    w = await harness.fake_worker()
    job = await w.lease_job()
    assert job["job_id"] == first and job["std"] == "gnu++17" and job["max_steps"] == 3000
    assert (await w.complete(job)).status_code == 204
    for _ in range(40):  # nhiều hơn 30 lượt/giờ: trúng cache không bị tính
        r2 = await post_run(harness.client)
        assert r2.status_code == 200, r2.text
    v = (await harness.client.get(f"/api/v1/runs/{r2.json()['id']}")).json()
    assert r2.json()["id"] != first
    assert v["state"] == "done" and v["cached"] is True and v["result"]["status"] == "ok"
    assert v["result"]["steps"] == 3 and v["trace_url"].endswith("/trace")
    assert (await w.lease()).status_code == 204  # không có việc mới cho worker


async def test_timeout_results_are_not_cached(harness: Harness):
    await post_run(harness.client)
    w = await harness.fake_worker()
    job = await w.lease_job()
    await w.complete(job, status="timeout")
    r = await post_run(harness.client)
    assert r.status_code == 202  # chạy lại thật, không dùng trace quá thời gian cũ


async def test_concurrent_identical_runs_follow_one_leader(harness: Harness):
    a = (await post_run(harness.client)).json()["id"]
    b = (await post_run(harness.client)).json()["id"]
    c2 = harness.new_client("198.51.100.9")
    c = (await post_run(c2)).json()["id"]
    await c2.aclose()
    va = (await harness.client.get(f"/api/v1/runs/{b}")).json()
    assert va["state"] == "queued" and va["queue_position"] == 1
    w = await harness.fake_worker()
    job = await w.lease_job()
    assert job["job_id"] == a
    assert (await w.lease()).status_code == 204          # lượt đi theo không bao giờ được giao
    vb = (await harness.client.get(f"/api/v1/runs/{b}")).json()
    assert vb["state"] == "queued" and vb["queue_position"] == 0   # lượt dẫn đang chạy
    assert (await w.complete(job)).status_code == 204
    for rid in (a, b, c):
        v = (await harness.client.get(f"/api/v1/runs/{rid}")).json()
        assert v["state"] == "done" and v["result"]["status"] == "ok", v
    assert (await harness.client.get(f"/api/v1/runs/{b}")).json()["cached"] is True


async def test_queue_full_51st_job_is_503(harness: Harness):
    clients = [harness.new_client(f"198.51.100.{i}") for i in range(2)]
    try:
        for i in range(50):
            r = await post_run(clients[i % 2], code=program(i))
            assert r.status_code == 202, (i, r.text)
        r = await post_run(clients[0], code=program(50))
        assert r.status_code == 503 and r.json()["error"]["code"] == "busy"
        assert int(r.headers["retry-after"]) >= 5
        # trúng cache hoặc đi theo vẫn được khi bận
        assert (await post_run(clients[1], code=program(3))).status_code == 202
    finally:
        for c in clients:
            await c.aclose()


async def test_31st_run_in_an_hour_is_429(harness: Harness):
    for i in range(30):
        assert (await post_run(harness.client, code=program(i))).status_code == 202
    r = await post_run(harness.client, code=program(30))
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"
    assert 0 < int(r.headers["retry-after"]) <= 3600
    other = harness.new_client("198.51.100.77")  # trình duyệt khác không bị ảnh hưởng
    assert (await post_run(other, code=program(31))).status_code == 202
    await other.aclose()


async def test_ip_soft_limit_without_turnstile_is_429(database):
    from conftest import _reset
    await _reset(database)
    app = create_app(make_settings(runs_per_hour_ip_soft=2))
    async with LifespanManager(app):
        h = Harness(app, None)
        codes = []
        for i in range(3):
            c = h.new_client("192.0.2.50")  # cùng IP (phòng máy), cookie khác nhau
            codes.append((await post_run(c, code=program(i))).status_code)
            await c.aclose()
        assert codes == [202, 202, 429]


async def test_turnstile_session_and_soft_limit(database):
    import httpx

    from conftest import _reset
    from cpviz_api.turnstile import Turnstile
    await _reset(database)
    seen = []

    def handler(request: httpx.Request):
        form = dict(x.split("=") for x in request.content.decode().split("&"))
        seen.append(form)
        return httpx.Response(200, json={"success": form.get("response") == "good"})

    app = create_app(make_settings(runs_per_hour_ip_soft=1, turnstile_secret="sekret", turnstile_site_key="site"))
    async with LifespanManager(app):
        ctx = app.state.ctx
        await ctx.turnstile.aclose()
        ctx.turnstile = Turnstile("sekret", "https://ts.test/verify",
                                  httpx.AsyncClient(transport=httpx.MockTransport(handler)))
        h = Harness(app, None)
        c = h.new_client("192.0.2.60")
        r = await post_run(c)
        assert r.status_code == 401 and r.json()["error"]["code"] == "session_required"
        assert r.json()["error"]["turnstile_site_key"] == "site"
        assert (await c.post("/api/v1/session", json={"turnstile_token": "bad"})).status_code == 403
        r = await c.post("/api/v1/session", json={"turnstile_token": "good"})
        assert r.status_code == 200 and "cpviz_bid=" in r.headers["set-cookie"]
        assert "remoteip" not in seen[-1]  # không gửi IP người dùng sang Cloudflare
        assert (await post_run(c, code=program(1))).status_code == 202
        r = await post_run(c, code=program(2))  # quá 1/giờ/IP: đòi Turnstile thay vì chặn
        assert r.status_code == 403 and r.json()["error"]["code"] == "turnstile_required"
        assert (await post_run(c, code=program(3), turnstile_token="bad")).status_code == 403
        assert (await post_run(c, code=program(4), turnstile_token="good")).status_code == 202
        await c.aclose()


async def test_read_only_switch(harness: Harness):
    from cpviz_api.__main__ import _read_only
    r = await post_run(harness.client)
    rid = r.json()["id"]
    assert await _read_only(harness.ctx.settings, "on") == "on"
    harness.ctx.invalidate_flags()
    r = await post_run(harness.client, code=program(9))
    assert r.status_code == 503 and r.json()["error"]["code"] == "read_only"
    assert (await harness.client.get(f"/api/v1/runs/{rid}")).status_code == 200   # xem vẫn được
    cfg = (await harness.client.get("/api/v1/config")).json()
    assert cfg["read_only"] is True
    await _read_only(harness.ctx.settings, "off")
    harness.ctx.invalidate_flags()
    assert (await post_run(harness.client, code=program(9))).status_code == 202


def parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        ev, data = None, None
        for line in block.splitlines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        if ev:
            events.append((ev, data))
    return events


async def test_sse_reports_queued_running_done(harness: Harness):
    rid = (await post_run(harness.client)).json()["id"]
    w = await harness.fake_worker()

    async def watch():
        r = await harness.client.get(f"/api/v1/runs/{rid}/events")
        assert r.headers["content-type"].startswith("text/event-stream")
        return parse_sse(r.text)

    task = asyncio.create_task(watch())
    await asyncio.sleep(0.4)
    job = await w.lease_job()
    await asyncio.sleep(0.4)
    await w.complete(job)
    events = await asyncio.wait_for(task, 10)
    names = [e for e, _ in events]
    assert names == ["queued", "running", "done"], names
    done = events[-1][1]
    assert done["result"]["status"] == "ok" and "code" not in done


async def test_sse_on_finished_run_sends_done_immediately(harness: Harness):
    rid = (await post_run(harness.client)).json()["id"]
    w = await harness.fake_worker()
    await w.complete(await w.lease_job())
    r = await harness.client.get(f"/api/v1/runs/{rid}/events")
    assert [e for e, _ in parse_sse(r.text)] == ["done"]
    assert (await harness.client.get("/api/v1/runs/nope/events")).status_code == 404


async def test_trace_served_gzip_with_etag(harness: Harness):
    rid = (await post_run(harness.client)).json()["id"]
    assert (await harness.client.get(f"/api/v1/runs/{rid}/trace")).status_code == 404
    w = await harness.fake_worker()
    await w.complete(await w.lease_job())
    url = f"/api/v1/runs/{rid}/trace"
    r = await harness.client.get(url, headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers["content-encoding"] == "gzip"
    assert r.headers["content-type"].startswith("application/json")
    assert "immutable" in r.headers["cache-control"] and r.headers["x-content-type-options"] == "nosniff"
    trace = r.json()  # httpx tự giải nén
    assert trace["code"] == SAMPLE_CODE and len(trace["steps"]) == 3
    etag = r.headers["etag"]
    r304 = await harness.client.get(url, headers={"If-None-Match": etag})
    assert r304.status_code == 304
    plain = await harness.client.get(url, headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.json() == trace
    row = (await harness.sql("SELECT gz_size, raw_size FROM traces"))[0]
    assert gzip.decompress((await harness.sql("SELECT gz FROM traces"))[0]["gz"])
    assert row["gz_size"] < row["raw_size"]


async def test_health_and_config(harness: Harness):
    h = (await harness.client.get("/api/v1/health")).json()
    assert h == {"status": "ok", "db": True, "valkey": True, "queue_depth": 0, "read_only": False}
    c = (await harness.client.get("/api/v1/config")).json()
    assert c["max_code_bytes"] == 65536 and c["std_options"] == ["gnu++17", "gnu++20"]
    assert c["engine_version"] == harness.ctx.engine.fingerprint and c["turnstile_site_key"] is None


async def test_sse_connection_cap_is_503_before_streaming(harness: Harness):
    rid = (await post_run(harness.client)).json()["id"]
    harness.ctx.sse_connections = harness.ctx.settings.sse_max_connections
    r = await harness.client.get(f"/api/v1/runs/{rid}/events")
    assert r.status_code == 503 and r.json()["error"]["code"] == "too_many_streams"
    harness.ctx.sse_connections = 0
