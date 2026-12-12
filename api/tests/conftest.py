"""Hạ tầng test API: Postgres + Valkey THẬT (không giả lập), mỗi test một app mới.

Biến môi trường:
    CPVIZ_TEST_DATABASE_URL   mặc định postgresql+asyncpg://postgres@127.0.0.1:5432/cpviz_test
                              (database bị XOÁ và tạo lại đầu phiên test)
    CPVIZ_TEST_VALKEY_URL     mặc định redis://127.0.0.1:6379/15 (FLUSHDB trước mỗi test)
    CPVIZ_TEST_REQUIRE_SERVICES=1   thiếu dịch vụ thì báo lỗi thay vì bỏ qua (CI đặt)

CI (.github/workflows/api.yml) chạy service postgres:18 và valkey/valkey:9.1.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import os
import sys
from urllib.parse import urlsplit, urlunsplit

import httpx
import pytest
from asgi_lifespan import LifespanManager

HERE = os.path.dirname(os.path.abspath(__file__))
API_DIR = os.path.dirname(HERE)
ROOT = os.path.dirname(API_DIR)
sys.path.insert(0, API_DIR)

from cpviz_api.config import Settings  # noqa: E402
from cpviz_api.main import create_app  # noqa: E402

DB_URL = os.environ.get("CPVIZ_TEST_DATABASE_URL", "postgresql+asyncpg://postgres@127.0.0.1:5432/cpviz_test")
VK_URL = os.environ.get("CPVIZ_TEST_VALKEY_URL", "redis://127.0.0.1:6379/15")
REQUIRE = os.environ.get("CPVIZ_TEST_REQUIRE_SERVICES") == "1"

TABLES = ["feedback", "shares", "runs", "traces", "ai_explanations", "worker_tokens", "app_flags"]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _admin_url(url: str) -> tuple[str, str]:
    parts = urlsplit(url.replace("postgresql+asyncpg://", "postgresql://"))
    dbname = parts.path.lstrip("/")
    return urlunsplit(parts._replace(path="/postgres")), dbname


async def _recreate_db() -> None:
    import asyncpg
    admin, name = _admin_url(DB_URL)
    conn = await asyncpg.connect(admin, timeout=5)
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{name}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def database() -> str:
    try:
        asyncio.run(_recreate_db())
        import valkey
        valkey.from_url(VK_URL, socket_connect_timeout=3).ping()
    except Exception as e:  # noqa: BLE001
        if REQUIRE:
            raise
        pytest.skip(f"cần Postgres + Valkey cho test API ({type(e).__name__}: {e})")
    from cpviz_api.__main__ import migrate
    migrate(Settings(database_url=DB_URL, cookie_secret="x" * 32, ip_hash_secret="y" * 32))
    return DB_URL


def make_settings(**kw) -> Settings:
    base = dict(env="test", database_url=DB_URL, valkey_url=VK_URL, cookie_secret="c" * 40,
                ip_hash_secret="i" * 40, cookie_secure=False, background=False, sse_poll_s=0.2,
                detect_timeout_s=10.0)
    base.update(kw)
    return Settings(**base)


async def _reset(db_url: str) -> None:
    import asyncpg
    import valkey.asyncio as va
    conn = await asyncpg.connect(db_url.replace("postgresql+asyncpg://", "postgresql://"))
    try:
        await conn.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")
    finally:
        await conn.close()
    vk = va.from_url(VK_URL)
    await vk.flushdb()
    await vk.aclose()


class Harness:
    """App + client trình duyệt + tiện ích cho worker giả."""

    def __init__(self, app, client: httpx.AsyncClient) -> None:
        self.app = app
        self.client = client

    @property
    def ctx(self):
        return self.app.state.ctx

    def new_client(self, ip: str = "203.0.113.7") -> httpx.AsyncClient:
        transport = httpx.ASGITransport(app=self.app, client=(ip, 50000))
        return httpx.AsyncClient(transport=transport, base_url="http://test")

    async def worker_token(self, name: str = "w1") -> str:
        from cpviz_api.__main__ import _token_create
        return await _token_create(self.ctx.settings, name)

    async def fake_worker(self, name: str = "w1") -> "FakeWorker":
        return FakeWorker(self.new_client("10.0.0.2"), await self.worker_token(name), self.ctx.engine.fingerprint)

    async def sql(self, query: str, *args):
        from sqlalchemy import text
        async with self.ctx.db.begin() as conn:
            res = await conn.execute(text(query), _named(args))
            return res.mappings().all() if res.returns_rows else None


def _named(args) -> dict:
    return {f"p{i}": v for i, v in enumerate(args)}


class FakeWorker:
    def __init__(self, client: httpx.AsyncClient, token: str, engine_version: str) -> None:
        self.client = client
        self.token = token
        self.engine_version = engine_version

    def headers(self, **extra) -> dict:
        return {"Authorization": f"Bearer {self.token}", **extra}

    async def lease(self, wait_s: float = 0.0, engine_version: str | None = None) -> httpx.Response:
        return await self.client.post("/internal/v1/lease", headers=self.headers(), json={
            "engine_version": engine_version or self.engine_version, "toolchain": "g++ test", "wait_s": wait_s})

    async def lease_job(self, wait_s: float = 0.0) -> dict:
        r = await self.lease(wait_s)
        assert r.status_code == 200, r.text
        return r.json()

    async def heartbeat(self, job: dict, token: str | None = None) -> httpx.Response:
        return await self.client.post(f"/internal/v1/jobs/{job['job_id']}/heartbeat",
                                      headers=self.headers(**{"X-Lease-Token": token or job["lease_token"]}))

    async def submit(self, job: dict, envelope: dict | None = None, *, raw: bytes | None = None,
                     compress: bool = True, token: str | None = None) -> httpx.Response:
        if raw is None:
            raw = json.dumps(envelope, ensure_ascii=False).encode()
        headers = self.headers(**{"X-Lease-Token": token or job["lease_token"], "Content-Type": "application/json"})
        if compress:
            raw = gzip.compress(raw)
            headers["Content-Encoding"] = "gzip"
        return await self.client.put(f"/internal/v1/jobs/{job['job_id']}/result", content=raw, headers=headers)

    async def complete(self, job: dict, **kw) -> httpx.Response:
        return await self.submit(job, ok_envelope(job["code"], job["stdin"], **kw))


def make_trace(code: str, stdin: str = "", *, status: str = "finished", n_steps: int = 3,
               stdout: str = "3\n", value=1) -> dict:
    n_lines = code.count("\n") + 1
    line = min(3, n_lines)
    steps = []
    for i in range(n_steps):
        steps.append({"step": i, "line": line, "func": "main", "depth": 1,
                      "stack": [{"func": "main", "line": line,
                                 "locals": {"a": {"type": "int", "value": value, "kind": "scalar"}}}],
                      "globals": {}, "changed": [], "stdout_len": len(stdout) if i == n_steps - 1 else 0})
    return {"version": 1, "source_path": "main.cpp", "code": code, "input": stdin, "status": status,
            "error": None if status == "finished" else "lỗi", "exit_code": 0 if status == "finished" else None,
            "stopped_line": None, "stdout": stdout, "stdout_truncated": False, "notes": [],
            "line_counts": {str(line): n_steps}, "elapsed_s": 0.4,
            "limits": {"max_steps": 3000, "time_limit_s": 10, "max_elems": 64, "max_value_chars": 200},
            "steps": steps}


def ok_envelope(code: str, stdin: str = "", trace: dict | None = None, **trace_kw) -> dict:
    return {"version": 1, "status": "ok", "trace": trace if trace is not None else make_trace(code, stdin, **trace_kw),
            "trace_error": None, "program_stdout": "3\n", "engine_stderr": "",
            "sandbox": {"verdict": "ok", "wall_s": 1.2, "cpu_s": 1.0, "mem_peak_mb": 200.0, "oom_killed": False,
                        "cgroup": "v2", "exit_code": 0}, "toolchain": "g++ (Ubuntu 13.3.0) | GNU gdb 15.1"}


SAMPLE_CODE = "#include <cstdio>\nint main() {\n    int a, b; scanf(\"%d %d\", &a, &b);\n    printf(\"%d\\n\", a + b);\n}\n"


@pytest.fixture
async def harness(database):
    await _reset(database)
    app = create_app(make_settings())
    async with LifespanManager(app):
        h = Harness(app, None)
        h.client = h.new_client()
        try:
            yield h
        finally:
            await h.client.aclose()


@pytest.fixture
def settings_factory():
    return make_settings
