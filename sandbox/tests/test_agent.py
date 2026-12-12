"""Worker agent (agent.py) với API giả, không cần root hay jail: logic nhận việc, heartbeat,
gửi kết quả, xử lý lỗi. Đường đầu-cuối với API thật + jail thật: api/tests/test_agent_e2e.py.

    python3 -m pytest sandbox/tests/test_agent.py -v
"""
import gzip
import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cpviz_sandbox import agent as agent_mod  # noqa: E402
from cpviz_sandbox.job import DEFAULT_ENGINE  # noqa: E402
from cpviz_sandbox.agent import (Agent, AgentConfig, ApiClient, AuthError, LeaseLost,  # noqa: E402
                                 build_envelope)


class FakeApi:
    def __init__(self, jobs=(), lose_lease=False, submit_errors=()):
        self.jobs = list(jobs)
        self.lose_lease = lose_lease
        self.submit_errors = list(submit_errors)
        self.submitted = []
        self.heartbeats = 0
        self.lease_calls = 0

    def lease(self, engine_version, toolchain, wait_s):
        self.lease_calls += 1
        return self.jobs.pop(0) if self.jobs else None

    def heartbeat(self, job_id, token):
        self.heartbeats += 1
        return not self.lose_lease

    def submit(self, job_id, token, payload):
        if self.submit_errors:
            raise self.submit_errors.pop(0)
        self.submitted.append((job_id, token, json.loads(gzip.decompress(payload))))


def make_agent(api, monkeypatch, result=None, calls=None):
    def fake_run(code, stdin, **kw):
        if calls is not None:
            calls.append((code, stdin, kw))
        return result or {"status": "ok", "trace": {"version": 1, "status": "finished", "steps": []},
                          "trace_error": None, "program_stdout": "6\n", "engine_stderr": "",
                          "sandbox": {"verdict": "ok"}}
    monkeypatch.setattr(agent_mod, "run_trace_job", fake_run)
    monkeypatch.setattr(agent_mod, "toolchain_id", lambda: "g++ fake | gdb fake")
    cfg = AgentConfig(api_url="https://api.test", token="cpvw_x", slots=1)
    return Agent(cfg, client=api)


JOB = {"job_id": "abc", "lease_token": "tok", "code": "int main(){}", "stdin": "", "std": "gnu++17"}


def test_engine_fingerprint_of_mounted_engine():
    fp = agent_mod.engine_fingerprint(DEFAULT_ENGINE)
    assert len(fp) == 16 and all(c in "0123456789abcdef" for c in fp)
    # trong repo: trùng với cpviz_engine.version (API tính bằng chính hàm đó)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    eng = os.path.join(root, "engine", "cpviz_engine")
    if os.path.isfile(os.path.join(eng, "version.py")) and os.path.samefile(eng, DEFAULT_ENGINE):
        sys.path.insert(0, os.path.join(root, "engine"))
        from cpviz_engine.version import engine_fingerprint
        assert fp == engine_fingerprint(eng)


def test_process_runs_job_and_submits_envelope(monkeypatch):
    api, calls = FakeApi(), []
    a = make_agent(api, monkeypatch, calls=calls)
    a.process(dict(JOB, std="gnu++20"), uid=60001)
    code, stdin, kw = calls[0]
    assert kw["extra_args"] == ["--std", "gnu++20"] and kw["uid"] == 60001
    job_id, token, env = api.submitted[0]
    assert (job_id, token) == ("abc", "tok")
    assert env["version"] == 1 and env["status"] == "ok" and env["toolchain"] == "g++ fake | gdb fake"
    assert a.jobs_done == 1


def test_std_outside_allowlist_is_never_passed_to_gpp(monkeypatch):
    api, calls = FakeApi(), []
    a = make_agent(api, monkeypatch, calls=calls)
    a.process(dict(JOB, std="c++17 -fplugin=/tmp/x.so"))
    assert calls == []
    assert api.submitted[0][2]["status"] == "rejected"


def test_lost_lease_drops_result(monkeypatch):
    api = FakeApi(lose_lease=True)
    monkeypatch.setattr(agent_mod, "HEARTBEAT_S", 0.01)
    a = make_agent(api, monkeypatch)
    real = agent_mod.run_trace_job

    def slow(code, stdin, **kw):
        threading.Event().wait(0.2)
        return real(code, stdin, **kw)
    monkeypatch.setattr(agent_mod, "run_trace_job", slow)
    a.process(JOB)
    assert api.heartbeats >= 1 and api.submitted == []


def test_submit_retries_transient_errors_and_stops_on_lease_lost(monkeypatch):
    monkeypatch.setattr(agent_mod.time, "sleep", lambda s: None)
    api = FakeApi(submit_errors=[OSError("reset"), OSError("503")])
    a = make_agent(api, monkeypatch)
    a.process(JOB)
    assert len(api.submitted) == 1
    api2 = FakeApi(submit_errors=[LeaseLost("409")])
    b = make_agent(api2, monkeypatch)
    b.process(JOB)
    assert api2.submitted == [] and b.jobs_done == 0


def test_sandbox_exception_becomes_sandbox_error(monkeypatch):
    api = FakeApi()
    a = make_agent(api, monkeypatch)

    def boom(*a, **k):
        raise RuntimeError("jail exploded")
    monkeypatch.setattr(agent_mod, "run_trace_job", boom)
    a.process(JOB)
    assert api.submitted[0][2]["status"] == "sandbox_error"


def test_build_envelope_refuses_nan():
    env = json.loads(gzip.decompress(build_envelope(
        {"status": "ok", "trace": {"x": float("nan")}, "program_stdout": "", "sandbox": None}, "tc")))
    assert env["status"] == "engine_error" and env["trace"] is None


def test_slot_loop_backs_off_on_auth_error(monkeypatch):
    class Revoked(FakeApi):
        def lease(self, *a):
            self.lease_calls += 1
            raise AuthError("revoked")
    api = Revoked()
    a = make_agent(api, monkeypatch)
    waits = []
    monkeypatch.setattr(a.stop, "wait", lambda t=None: (waits.append(t), a.stop.set())[1] or True)
    a._slot(0)
    assert api.lease_calls == 1 and waits and waits[0] >= 48   # ~60 s ± 20%


def test_api_client_requires_https():
    with pytest.raises(SystemExit):
        ApiClient(AgentConfig(api_url="http://api.test", token="x"))
    ApiClient(AgentConfig(api_url="http://127.0.0.1:1", token="x", allow_http=True))


def test_config_from_env(monkeypatch, tmp_path):
    tf = tmp_path / "token"
    tf.write_text("cpvw_fromfile\n")
    monkeypatch.delenv("CPVIZ_WORKER_TOKEN", raising=False)
    monkeypatch.setenv("CPVIZ_WORKER_TOKEN_FILE", str(tf))
    monkeypatch.setenv("CPVIZ_API_URL", "https://api.test/")
    monkeypatch.setenv("CPVIZ_SLOTS", "5")
    cfg = AgentConfig.from_env()
    assert cfg.token == "cpvw_fromfile" and cfg.api_url == "https://api.test" and cfg.slots == 5
    monkeypatch.delenv("CPVIZ_API_URL")
    with pytest.raises(SystemExit):
        AgentConfig.from_env()
