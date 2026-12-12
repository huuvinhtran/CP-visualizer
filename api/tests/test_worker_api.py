"""Endpoint nội bộ cho worker: xác thực, lease, heartbeat, reaper, và kết quả độc hại."""
from __future__ import annotations

import asyncio
import gzip
import json
import os
import time

import pytest

from conftest import SAMPLE_CODE, Harness, make_trace, ok_envelope
from cpviz_api import maintenance

pytestmark = pytest.mark.anyio


async def queue_one(h: Harness, code: str = SAMPLE_CODE, stdin: str = "1 2\n") -> str:
    r = await h.client.post("/api/v1/runs", json={"code": code, "stdin": stdin})
    assert r.status_code == 202, r.text
    return r.json()["id"]


async def view(h: Harness, rid: str) -> dict:
    return (await h.client.get(f"/api/v1/runs/{rid}")).json()


# ------------------------------------------------------------------ xác thực

async def test_worker_auth(harness: Harness):
    c = harness.new_client("10.0.0.3")
    body = {"engine_version": harness.ctx.engine.fingerprint}
    assert (await c.post("/internal/v1/lease", json=body)).status_code == 401
    r = await c.post("/internal/v1/lease", json=body, headers={"Authorization": "Bearer cpvw_nope"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "worker_auth"
    w = await harness.fake_worker("w-revoke")
    assert (await w.lease()).status_code == 204
    from cpviz_api.__main__ import _token_list, _token_revoke
    assert await _token_revoke(harness.ctx.settings, "w-revoke")
    assert (await w.lease()).status_code == 401
    rows = await _token_list(harness.ctx.settings)
    assert rows[0]["revoked_at"] is not None and rows[0]["token_hash"] != w.token  # chỉ lưu băm
    await c.aclose()


async def test_engine_mismatch_is_409_and_recorded(harness: Harness):
    await queue_one(harness)
    w = await harness.fake_worker()
    r = await w.lease(engine_version="0000000000000000")
    assert r.status_code == 409
    err = r.json()["error"]
    assert err["code"] == "engine_mismatch" and err["expected"] == harness.ctx.engine.fingerprint
    rows = await harness.sql("SELECT last_engine_version FROM worker_tokens")
    assert rows[0]["last_engine_version"] == "0000000000000000"


# ------------------------------------------------------------------ lease

async def test_lease_empty_queue_returns_204(harness: Harness):
    w = await harness.fake_worker()
    t0 = time.monotonic()
    assert (await w.lease(wait_s=0)).status_code == 204
    assert time.monotonic() - t0 < 1.0


async def test_long_poll_wakes_up_when_a_job_arrives(harness: Harness):
    w = await harness.fake_worker()

    async def later():
        await asyncio.sleep(0.5)
        return await queue_one(harness)

    t0 = time.monotonic()
    task = asyncio.create_task(later())
    r = await w.lease(wait_s=10)
    rid = await task
    assert r.status_code == 200 and r.json()["job_id"] == rid
    assert time.monotonic() - t0 < 3.0


async def test_one_job_is_leased_only_once(harness: Harness):
    rid = await queue_one(harness)
    w1, w2 = await harness.fake_worker("a"), await harness.fake_worker("b")
    r1, r2 = await asyncio.gather(w1.lease(wait_s=1), w2.lease(wait_s=1))
    codes = sorted([r1.status_code, r2.status_code])
    assert codes == [200, 204]
    job = (r1 if r1.status_code == 200 else r2).json()
    assert job["job_id"] == rid and job["attempt"] == 1 and job["lease_seconds"] == 60
    assert (await view(harness, rid))["state"] == "running"


async def test_jobs_are_leased_in_fifo_order(harness: Harness):
    ids = [await queue_one(harness, SAMPLE_CODE + f"// {i}\n") for i in range(3)]
    w = await harness.fake_worker()
    got = [(await w.lease_job())["job_id"] for _ in range(3)]
    assert got == ids


async def test_heartbeat_and_wrong_lease_token(harness: Harness):
    await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    before = (await harness.sql("SELECT leased_until FROM runs"))[0]["leased_until"]
    await asyncio.sleep(0.05)
    assert (await w.heartbeat(job)).status_code == 204
    after = (await harness.sql("SELECT leased_until FROM runs"))[0]["leased_until"]
    assert after > before
    r = await w.heartbeat(job, token="wrong")
    assert r.status_code == 409 and r.json()["error"]["code"] == "lease_lost"
    r = await w.submit(job, ok_envelope(job["code"], job["stdin"]), token="wrong")
    assert r.status_code == 409
    assert (await w.complete(job)).status_code == 204
    assert (await w.complete(job)).status_code == 409   # gửi lại lần hai
    assert (await w.heartbeat(job)).status_code == 409


async def test_expired_lease_is_requeued_then_fails_after_max_attempts(harness: Harness):
    rid = await queue_one(harness)
    w1, w2 = await harness.fake_worker("a"), await harness.fake_worker("b")
    old = await w1.lease_job()
    await harness.sql("UPDATE runs SET leased_until = now() - interval '1 second'")
    requeued, finished = await maintenance.reap_once(harness.ctx)
    assert requeued == [rid] and finished == []
    v = await view(harness, rid)
    assert v["state"] == "queued"
    new = await w2.lease_job()
    assert new["job_id"] == rid and new["attempt"] == 2
    # worker cũ (bị coi là chết) gửi kết quả muộn: không được ghi đè
    assert (await w1.complete(old)).status_code == 409
    assert (await w1.heartbeat(old)).status_code == 409
    for attempt in (2, 3):
        await harness.sql("UPDATE runs SET leased_until = now() - interval '1 second'")
        requeued, finished = await maintenance.reap_once(harness.ctx)
        if attempt < 3:
            assert requeued == [rid]
            await w2.lease_job()
        else:
            assert finished == [rid]
    v = await view(harness, rid)
    assert v["state"] == "done" and v["result"]["status"] == "lease_expired"
    assert v["trace_url"] is None


async def test_failed_leader_finishes_its_followers(harness: Harness):
    a = await queue_one(harness)
    b = await queue_one(harness)
    w = await harness.fake_worker()
    await w.lease_job()
    await harness.sql("UPDATE runs SET attempts = 3, leased_until = now() - interval '1 second' WHERE id = :p0", a)
    _requeued, finished = await maintenance.reap_once(harness.ctx)
    assert set(finished) == {a, b}
    assert (await view(harness, b))["result"]["status"] == "lease_expired"


async def test_sandbox_error_is_retried(harness: Harness):
    rid = await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    env = {"version": 1, "status": "sandbox_error", "trace": None, "trace_error": "jail setup",
           "program_stdout": "", "engine_stderr": "boom", "sandbox": None, "toolchain": "x"}
    assert (await w.submit(job, env)).status_code == 204
    assert (await view(harness, rid))["state"] == "queued"
    job2 = await w.lease_job()
    assert job2["attempt"] == 2
    await w.submit(job2, env)
    job3 = await w.lease_job()
    await w.submit(job3, env)            # lần thứ 3: hết lượt thử → xong với lỗi hệ thống
    v = await view(harness, rid)
    assert v["state"] == "done" and v["result"]["status"] == "sandbox_error"


# ------------------------------------------------------------------ kết quả hợp lệ

async def test_ok_result_is_stored_and_worker_stats_updated(harness: Harness):
    rid = await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    assert (await w.complete(job)).status_code == 204
    v = await view(harness, rid)
    res = v["result"]
    assert res["status"] == "ok" and res["trace_status"] == "finished" and res["exit_code"] == 0
    assert res["steps"] == 3 and res["line_counts_top"] == [[3, 3]] and "engine_stderr" not in res
    assert "sandbox" not in res and "program_stdout" not in res   # có trace: stdout nằm trong trace
    row = (await harness.sql("SELECT toolchain, cacheable, result_meta FROM runs WHERE id = :p0", rid))[0]
    assert row["toolchain"].startswith("g++") and row["cacheable"] is True
    assert row["result_meta"]["sandbox"]["mem_peak_mb"] == 200.0
    wt = (await harness.sql("SELECT jobs_done, invalid_results FROM worker_tokens"))[0]
    assert wt["jobs_done"] == 1 and wt["invalid_results"] == 0


async def test_memory_limit_with_partial_trace_and_without(harness: Harness):
    a = await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    env = ok_envelope(job["code"], job["stdin"], status="runtime_error")
    env["status"] = "memory_limit"
    assert (await w.submit(job, env)).status_code == 204
    v = await view(harness, a)
    assert v["result"]["status"] == "memory_limit" and v["result"]["has_trace"] is True
    b = await queue_one(harness, SAMPLE_CODE + "// b\n")
    job = await w.lease_job()
    env = {"version": 1, "status": "timeout", "trace": None, "trace_error": None,
           "program_stdout": "partial <b>out</b>", "engine_stderr": "", "sandbox": {"verdict": "timeout"},
           "toolchain": "x"}
    assert (await w.submit(job, env)).status_code == 204
    v = await view(harness, b)
    assert v["result"] == {"status": "timeout", "trace_status": None, "has_trace": False,
                           "program_stdout": "partial <b>out</b>"}


async def test_large_uncompressed_result_overrides_app_body_limit(harness: Harness):
    """Route nhận kết quả có giới hạn riêng 16 MiB, ghi đè giới hạn 256 KiB của cả app."""
    rid = await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    raw = json.dumps(ok_envelope(job["code"], job["stdin"], n_steps=2000)).encode()
    assert len(raw) > 300 * 1024
    assert (await w.submit(job, raw=raw, compress=False)).status_code == 204
    assert (await view(harness, rid))["result"]["steps"] == 2000


async def test_uncompressed_result_is_accepted(harness: Harness):
    rid = await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    r = await w.submit(job, ok_envelope(job["code"], job["stdin"]), compress=False)
    assert r.status_code == 204 and (await view(harness, rid))["result"]["status"] == "ok"


# ------------------------------------------------------------------ kết quả độc hại

async def _expect_invalid(h: Harness, w, job, rid, **submit_kw):
    r = await w.submit(job, **submit_kw)
    assert r.status_code == 204, r.text
    v = await view(h, rid)
    assert v["state"] == "done" and v["result"]["status"] == "invalid_trace", v["result"]
    assert v["trace_url"] is None
    rows = await h.sql("SELECT count(*) AS n FROM traces")
    assert rows[0]["n"] == 0
    return v


@pytest.mark.parametrize("case", [
    "nan", "infinity", "big_int_number", "forged_code", "forged_input", "unknown_field", "deep_nesting",
    "ok_without_trace", "line_out_of_range", "wrong_version", "not_object", "trace_with_timeout_status",
    "bad_step_order", "huge_string_value",
])
async def test_malicious_results_become_invalid_trace(harness: Harness, case):
    rid = await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    code, stdin = job["code"], job["stdin"]
    env = ok_envelope(code, stdin)
    raw = None
    if case == "nan":
        raw = json.dumps(env).replace('"elapsed_s": 0.4', '"elapsed_s": NaN').encode()
        assert b"NaN" in raw
    elif case == "infinity":
        raw = json.dumps(env).replace('"value": 1', '"value": Infinity', 1).encode()
    elif case == "big_int_number":
        env["trace"]["steps"][0]["stack"][0]["locals"]["a"]["value"] = 2 ** 60   # phải là chuỗi
    elif case == "forged_code":
        env["trace"]["code"] = code + "// khác\n"
    elif case == "forged_input":
        env["trace"]["input"] = "9 9\n"
    elif case == "unknown_field":
        env["extra"] = "x"
    elif case == "deep_nesting":
        raw = (b'{"version": 1, "status": "ok", "trace": ' + b"[" * 200_000 + b"]" * 200_000 + b"}")
    elif case == "ok_without_trace":
        env["trace"] = None
    elif case == "line_out_of_range":
        for st in env["trace"]["steps"]:
            st["line"] = 999
            st["stack"][0]["line"] = 999
    elif case == "wrong_version":
        env["version"] = 2
    elif case == "not_object":
        raw = b"[1, 2, 3]"
    elif case == "trace_with_timeout_status":
        env["status"] = "timeout"   # status không có trace mà lại kèm trace
    elif case == "bad_step_order":
        env["trace"]["steps"][1]["step"] = 7
    elif case == "huge_string_value":
        env["trace"]["steps"][0]["stack"][0]["locals"]["a"] = {"type": "x", "value": "A" * 5000, "kind": "string"}
    v = await _expect_invalid(harness, w, job, rid, envelope=None if raw is not None else env, raw=raw)
    wt = (await harness.sql("SELECT invalid_results FROM worker_tokens"))[0]
    assert wt["invalid_results"] == 1
    row = (await harness.sql("SELECT result_meta FROM runs WHERE id = :p0", rid))[0]
    assert row["result_meta"]["reject_reason"]       # lý do lưu nội bộ, không trả ra ngoài
    assert "reject_reason" not in v["result"]


async def test_decompression_bomb_is_413(harness: Harness):
    rid = await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    bomb = gzip.compress(b"0" * (40 * 1024 * 1024), compresslevel=9)   # 40 MiB → ~40 KiB
    assert len(bomb) < 100_000
    r = await w.client.put(f"/internal/v1/jobs/{rid}/result", content=bomb,
                           headers=w.headers(**{"X-Lease-Token": job["lease_token"], "Content-Encoding": "gzip"}))
    assert r.status_code == 413 and r.json()["error"]["code"] == "result_too_large"
    assert (await view(harness, rid))["state"] == "running"   # lease vẫn còn, worker thật gửi lại được
    assert (await w.complete(job)).status_code == 204


async def test_body_over_16mib_is_413(harness: Harness):
    await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    r = await w.submit(job, raw=os.urandom(16 * 1024 * 1024 + 10), compress=False)
    assert r.status_code == 413


async def test_bad_gzip_and_encoding(harness: Harness):
    rid = await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    hdr = w.headers(**{"X-Lease-Token": job["lease_token"], "Content-Encoding": "gzip"})
    r = await w.client.put(f"/internal/v1/jobs/{rid}/result", content=b"not gzip at all", headers=hdr)
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_gzip"
    truncated = gzip.compress(json.dumps(ok_envelope(job["code"], job["stdin"])).encode())[:-20]
    r = await w.client.put(f"/internal/v1/jobs/{rid}/result", content=truncated, headers=hdr)
    assert r.status_code == 400
    hdr["Content-Encoding"] = "br"
    r = await w.client.put(f"/internal/v1/jobs/{rid}/result", content=b"{}", headers=hdr)
    assert r.status_code == 415


async def test_xss_strings_are_kept_as_data(harness: Harness):
    """Chuỗi HTML trong trace hợp lệ vẫn được lưu nguyên văn: hiển thị an toàn là việc của frontend
    (chỉ dùng text node); API phục vụ với Content-Type JSON + nosniff."""
    rid = await queue_one(harness)
    w = await harness.fake_worker()
    job = await w.lease_job()
    trace = make_trace(job["code"], job["stdin"], stdout="<img src=x onerror=alert(1)>")
    assert (await w.submit(job, ok_envelope(job["code"], job["stdin"], trace=trace))).status_code == 204
    r = await harness.client.get(f"/api/v1/runs/{rid}/trace")
    assert r.json()["stdout"] == "<img src=x onerror=alert(1)>"
    assert r.headers["x-content-type-options"] == "nosniff"


async def test_queued_runs_from_old_engine_are_adopted_after_deploy(harness: Harness):
    rid = await queue_one(harness)
    await harness.sql("UPDATE runs SET engine_version = 'oldengine0000000', cache_key = 'old'")
    w = await harness.fake_worker()
    assert (await w.lease()).status_code == 204          # không worker nào nhận lượt engine cũ
    await maintenance.reap_once(harness.ctx)
    row = (await harness.sql("SELECT engine_version, cache_key FROM runs"))[0]
    assert row["engine_version"] == harness.ctx.engine.fingerprint and row["cache_key"] != "old"
    job = await w.lease_job()
    assert job["job_id"] == rid
