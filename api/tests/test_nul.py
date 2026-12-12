"""Ký tự NUL: Postgres không lưu được \\x00 trong text/JSONB, nhưng chương trình hợp lệ có thể
in byte 0 ra stdout, và code/input/phản hồi có thể chứa nó."""
from __future__ import annotations

import pytest

from conftest import SAMPLE_CODE, Harness, make_trace, ok_envelope

pytestmark = pytest.mark.anyio


async def test_program_printing_nul_bytes_completes(harness: Harness):
    rid = (await harness.client.post("/api/v1/runs", json={"code": SAMPLE_CODE, "stdin": "1 2\n"})).json()["id"]
    w = await harness.fake_worker()
    job = await w.lease_job()
    trace = make_trace(job["code"], job["stdin"], stdout="a\x00b", status="runtime_error")
    trace["error"] = "lỗi \x00 lạ"
    trace["notes"] = ["ghi chú \x00"]
    env = ok_envelope(job["code"], job["stdin"], trace=trace)
    env["program_stdout"] = "a\x00b"
    env["engine_stderr"] = "stderr \x00"
    env["toolchain"] = "g++\x00"
    r = await w.submit(job, env)
    assert r.status_code == 204, r.text
    v = (await harness.client.get(f"/api/v1/runs/{rid}")).json()
    assert v["result"]["status"] == "ok" and "\x00" not in v["result"]["error"]
    t = await harness.client.get(f"/api/v1/runs/{rid}/trace")
    assert t.json()["stdout"] == "a\x00b"          # trace (gzip) giữ nguyên byte 0


async def test_timeout_without_trace_with_nul_stdout(harness: Harness):
    rid = (await harness.client.post("/api/v1/runs", json={"code": SAMPLE_CODE})).json()["id"]
    w = await harness.fake_worker()
    job = await w.lease_job()
    env = {"version": 1, "status": "timeout", "trace": None, "program_stdout": "x\x00y", "sandbox": None}
    assert (await w.submit(job, env)).status_code == 204
    v = (await harness.client.get(f"/api/v1/runs/{rid}")).json()
    assert v["result"]["program_stdout"] == "x�y"


async def test_rejected_result_with_nul_in_reason(harness: Harness):
    rid = (await harness.client.post("/api/v1/runs", json={"code": SAMPLE_CODE})).json()["id"]
    w = await harness.fake_worker()
    job = await w.lease_job()
    env = ok_envelope(job["code"], job["stdin"])
    env["bad\x00field"] = 1
    assert (await w.submit(job, env)).status_code == 204
    assert (await harness.client.get(f"/api/v1/runs/{rid}")).json()["result"]["status"] == "invalid_trace"


async def test_nul_in_stdin_and_feedback_is_422(harness: Harness):
    r = await harness.client.post("/api/v1/runs", json={"code": SAMPLE_CODE, "stdin": "1\x002"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_stdin"
    r = await harness.client.post("/api/v1/feedback", json={"kind": "general", "comment": "a\x00b"})
    assert r.status_code == 422
    r = await harness.client.post("/api/v1/feedback", json={"kind": "general", "technique_id": "x\x00"})
    assert r.status_code == 422


async def test_lease_fields_from_worker_are_sanitized(harness: Harness):
    w = await harness.fake_worker()
    r = await w.client.post("/internal/v1/lease", headers=w.headers(),
                            json={"engine_version": "x\x00y", "toolchain": "t", "wait_s": 0})
    assert r.status_code == 422
    r = await w.client.post("/internal/v1/lease", headers=w.headers(),
                            json={"engine_version": w.engine_version, "toolchain": "g++\x00", "wait_s": 0})
    assert r.status_code == 204
    rows = await harness.sql("SELECT last_toolchain FROM worker_tokens")
    assert rows[0]["last_toolchain"] == "g++\ufffd"
