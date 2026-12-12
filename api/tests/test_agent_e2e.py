"""End-to-end: API thật (uvicorn, HTTP) + worker agent thật + jail thật + g++/gdb thật.

Cần root (jail tạo namespace, mount, cgroup), g++, gdb, libseccomp2. Bỏ qua nếu thiếu.
    sudo -E python -m pytest api/tests/test_agent_e2e.py -v
"""
from __future__ import annotations

import os
import shutil
import socket
import sys
import threading
import time

import httpx
import pytest

from conftest import ROOT, _reset, make_settings

pytestmark = [
    pytest.mark.sandbox,
    pytest.mark.skipif(os.geteuid() != 0 or not (shutil.which("g++") and shutil.which("gdb")),
                       reason="cần root + g++ + gdb cho sandbox thật"),
]

sys.path.insert(0, os.path.join(ROOT, "sandbox"))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, settings) -> None:
        import uvicorn

        from cpviz_api.main import create_app
        self.port = _free_port()
        self.app = create_app(settings)
        cfg = uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="warning", lifespan="on")
        self.server = uvicorn.Server(cfg)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def __enter__(self):
        self.thread.start()
        deadline = time.time() + 20
        while not self.server.started:
            if time.time() > deadline:
                raise RuntimeError("uvicorn không khởi động")
            time.sleep(0.05)
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(timeout=20)


CASES = {
    "sum": ("#include <bits/stdc++.h>\nusing namespace std;\nint main() {\n    int n; cin >> n;\n"
            "    long long s = 0;\n    for (int i = 0; i < n; i++) { int x; cin >> x; s += x; }\n"
            "    cout << s << endl;\n}\n", "3\n1 2 3\n"),
    "crlf_freopen": ("#include <bits/stdc++.h>\r\nusing namespace std;\r\nint main() {\r\n"
                     "    freopen(\"BAI.INP\", \"r\", stdin);\r\n    int a, b; cin >> a >> b;\r\n"
                     "    cout << a * b << '\\n';\r\n}\r\n", "6 7\r\n"),
    "compile_error": ("int main() {\n    int x = ;\n}\n", ""),
    "div_zero": ("#include <cstdio>\nint main() {\n    int a = 1, b = 0;\n    printf(\"%d\\n\", a / b);\n}\n", ""),
    "gnu20": ("#include <bits/stdc++.h>\nint main() {\n    auto s = std::views::iota(1, 4);\n"
              "    int t = 0;\n    for (int v : s) t += v;\n    std::printf(\"%d\\n\", t);\n}\n", ""),
}


def _diagnose(rid: str) -> str:
    """result_meta (sandbox, engine_stderr, trace_error) của một lượt: in ra khi test đỏ."""
    import asyncio

    import asyncpg

    from conftest import DB_URL

    async def fetch():
        conn = await asyncpg.connect(DB_URL.replace("postgresql+asyncpg://", "postgresql://"))
        try:
            return await conn.fetchrow("SELECT result_status, trace_status, result_meta FROM runs WHERE id = $1", rid)
        finally:
            await conn.close()
    return repr(dict(asyncio.run(fetch()) or {}))


def _wait_done(c: httpx.Client, rid: str, timeout: float = 90) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        v = c.get(f"/api/v1/runs/{rid}").json()
        if v["state"] == "done":
            return v
        time.sleep(0.3)
    raise AssertionError(f"lượt {rid} chưa xong sau {timeout} s: {v}")


def test_agent_runs_real_jobs_end_to_end(database):
    import asyncio

    from cpviz_api.__main__ import _token_create
    from cpviz_sandbox.agent import Agent, AgentConfig

    asyncio.run(_reset(database))
    settings = make_settings(background=True, reaper_interval_s=1.0)
    with Server(settings) as srv:
        token = asyncio.run(_token_create(settings, "e2e-worker"))
        cfg = AgentConfig(api_url=srv.url, token=token, slots=2, allow_http=True, lease_wait_s=2.0,
                          cleanup_interval_s=3600)
        agent = Agent(cfg)
        assert agent.engine_version == srv.app.state.ctx.engine.fingerprint
        t = threading.Thread(target=agent.run, kwargs={"install_signals": False}, daemon=True)
        t.start()
        try:
            with httpx.Client(base_url=srv.url, timeout=30) as c:
                ids = {}
                for name, (code, stdin) in CASES.items():
                    body = {"code": code, "stdin": stdin}
                    if name == "gnu20":
                        body["std"] = "gnu++20"
                    r = c.post("/api/v1/runs", json=body)
                    assert r.status_code == 202, r.text
                    ids[name] = r.json()["id"]
                res = {name: _wait_done(c, rid) for name, rid in ids.items()}
                bad = {name: _diagnose(ids[name]) for name, v in res.items() if v["result"]["status"] != "ok"}
                assert not bad, bad

                s = res["sum"]["result"]
                assert s["status"] == "ok" and s["trace_status"] == "finished" and s["exit_code"] == 0
                tr = c.get(f"/api/v1/runs/{ids['sum']}/trace").json()
                assert tr["stdout"] == "6\n" and tr["code"] == CASES["sum"][0] and len(tr["steps"]) > 5
                assert res["sum"]["techniques"] is not None and res["sum"]["detection_status"] == "ok"

                fr = res["crlf_freopen"]["result"]
                assert fr["status"] == "ok" and fr["trace_status"] == "finished", fr
                assert c.get(f"/api/v1/runs/{ids['crlf_freopen']}/trace").json()["stdout"] == "42\n"

                ce = res["compile_error"]["result"]
                assert ce["status"] == "ok" and ce["trace_status"] == "compile_error" and ce["error"]

                dz = res["div_zero"]["result"]
                assert dz["trace_status"] == "runtime_error" and dz["stopped_line"] == 4, dz

                g20 = res["gnu20"]["result"]
                assert g20["trace_status"] == "finished", g20
                assert c.get(f"/api/v1/runs/{ids['gnu20']}/trace").json()["stdout"] == "6\n"

                # chạy lại: trúng cache, không tốn worker
                r = c.post("/api/v1/runs", json={"code": CASES["sum"][0], "stdin": CASES["sum"][1]})
                assert r.status_code == 200 and r.json()["cached"] is True

                # SSE qua HTTP thật cho một lượt mới
                r = c.post("/api/v1/runs", json={"code": CASES["sum"][0], "stdin": "2\n5 5\n"})
                rid = r.json()["id"]
                events = []
                with c.stream("GET", f"/api/v1/runs/{rid}/events") as resp:
                    for line in resp.iter_lines():
                        if line.startswith("event:"):
                            events.append(line[6:].strip())
                assert events[0] in ("queued", "running", "done") and events[-1] == "done", events
                assert c.get(f"/api/v1/runs/{rid}/trace").json()["stdout"] == "10\n"
        finally:
            agent.request_stop()
            t.join(timeout=90)
        assert not t.is_alive()
        assert agent.jobs_done >= 6


def test_agent_with_wrong_engine_and_revoked_token_backs_off(database):
    import asyncio

    from cpviz_api.__main__ import _token_create
    from cpviz_sandbox.agent import ApiClient, AgentConfig, AuthError, EngineMismatch

    asyncio.run(_reset(database))
    settings = make_settings()
    with Server(settings) as srv:
        token = asyncio.run(_token_create(settings, "w"))
        client = ApiClient(AgentConfig(api_url=srv.url, token=token, allow_http=True))
        with pytest.raises(EngineMismatch):
            client.lease("0" * 16, "tc", 0)
        bad = ApiClient(AgentConfig(api_url=srv.url, token="cpvw_bad", allow_http=True))
        with pytest.raises(AuthError):
            bad.lease("0" * 16, "tc", 0)
    with pytest.raises(SystemExit):
        ApiClient(AgentConfig(api_url="http://example.com", token="x"))   # http:// bị từ chối mặc định
