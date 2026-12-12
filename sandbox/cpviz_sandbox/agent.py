"""Worker agent: nhận việc từ API qua HTTPS, chạy trong sandbox, gửi kết quả về (bước 4).

    CPVIZ_API_URL=https://api.example.com CPVIZ_WORKER_TOKEN=cpvw_... python3 -m cpviz_sandbox agent

Agent chạy NGOÀI jail trên máy worker, chỉ dùng thư viện chuẩn. Nó không giữ bí mật nào ngoài
token worker (thu hồi được ở API) và không nói chuyện với Postgres/Valkey: hỏi việc bằng
long-poll `POST /internal/v1/lease`, gia hạn lease mỗi 15 giây trong lúc chạy, rồi gửi kết quả
gzip bằng `PUT /internal/v1/jobs/{id}/result`. API kiểm tra lại mọi thứ agent gửi.

Mỗi slot (mặc định 3) là một luồng với uid riêng trong jail (60000, 60001, …) để RLIMIT_NPROC
(tính theo uid toàn máy) của slot này không ảnh hưởng slot khác. SIGTERM/SIGINT: ngừng nhận việc
mới, chạy nốt việc đang dở (tối đa ~30 giây), rồi thoát; nên đặt `docker stop -t 45`.

Biến môi trường:
    CPVIZ_API_URL            gốc URL của API (bắt buộc https://, trừ khi CPVIZ_ALLOW_HTTP=1)
    CPVIZ_WORKER_TOKEN       token worker (hoặc CPVIZ_WORKER_TOKEN_FILE: đường dẫn file chứa token)
    CPVIZ_SLOTS              số việc chạy song song (mặc định 3; worker 4 vCPU/8 GB)
    CPVIZ_CA_FILE            file CA riêng nếu API dùng chứng chỉ tự ký
    CPVIZ_SLOT_UID_BASE      uid của slot đầu tiên trong jail (mặc định 60000)
    CPVIZ_CLEANUP_INTERVAL_S dọn cgroup/thư mục sót lại định kỳ (mặc định 600)
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import random
import signal
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from .jail import cleanup_stale
from .job import DEFAULT_ENGINE, run_trace_job

log = logging.getLogger("cpviz_agent")

ENVELOPE_VERSION = 1
STD_ALLOWED = {"gnu++17", "gnu++20"}   # danh sách cho phép: giá trị đi thẳng vào cờ -std= của g++
HEARTBEAT_S = 15.0
MAX_RESPONSE = 1024 * 1024             # việc API giao (code + input ≤ 128 KiB) + phong bì


class AuthError(Exception):
    pass


class EngineMismatch(Exception):
    pass


class LeaseLost(Exception):
    pass


def engine_fingerprint(engine_dir: str) -> str:
    """Dấu vân tay của engine gắn vào jail (engine/cpviz_engine/version.py, nạp theo đường dẫn)."""
    import importlib.util

    path = os.path.join(engine_dir, "version.py")
    spec = importlib.util.spec_from_file_location("cpviz_agent_engine_version", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.engine_fingerprint(engine_dir)


def toolchain_id() -> str:
    parts = []
    for cmd in (["g++", "--version"], ["gdb", "--version"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
            parts.append(out.splitlines()[0].strip() if out else cmd[0] + " ?")
        except (OSError, subprocess.SubprocessError):
            parts.append(cmd[0] + " ?")
    return " | ".join(parts)[:200]


@dataclass
class AgentConfig:
    api_url: str
    token: str
    slots: int = 3
    engine_dir: str = DEFAULT_ENGINE
    ca_file: str | None = None
    allow_http: bool = False
    lease_wait_s: float = 20.0
    cleanup_interval_s: float = 600.0
    slot_uid_base: int = 60000
    require_cgroup: bool = False
    jail_kw: dict = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "AgentConfig":
        token = os.environ.get("CPVIZ_WORKER_TOKEN", "").strip()
        tf = os.environ.get("CPVIZ_WORKER_TOKEN_FILE")
        if not token and tf:
            with open(tf, encoding="utf-8") as f:
                token = f.read().strip()
        url = os.environ.get("CPVIZ_API_URL", "").strip().rstrip("/")
        if not url or not token:
            raise SystemExit("cần CPVIZ_API_URL và CPVIZ_WORKER_TOKEN (hoặc CPVIZ_WORKER_TOKEN_FILE)")
        return cls(api_url=url, token=token, slots=int(os.environ.get("CPVIZ_SLOTS", "3")),
                   ca_file=os.environ.get("CPVIZ_CA_FILE") or None,
                   allow_http=os.environ.get("CPVIZ_ALLOW_HTTP") == "1",
                   cleanup_interval_s=float(os.environ.get("CPVIZ_CLEANUP_INTERVAL_S", "600")),
                   slot_uid_base=int(os.environ.get("CPVIZ_SLOT_UID_BASE", "60000")),
                   require_cgroup=os.environ.get("CPVIZ_REQUIRE_CGROUP") == "1")


class ApiClient:
    def __init__(self, cfg: AgentConfig) -> None:
        if not cfg.api_url.startswith("https://") and not cfg.allow_http:
            raise SystemExit("CPVIZ_API_URL phải là https:// (đặt CPVIZ_ALLOW_HTTP=1 chỉ khi thử trên máy)")
        self.base = cfg.api_url
        self.token = cfg.token
        self.ctx = ssl.create_default_context(cafile=cfg.ca_file) if self.base.startswith("https://") else None
        # không theo redirect: token không được gửi sang nơi khác
        self.opener = urllib.request.build_opener(_NoRedirect,
                                                  urllib.request.HTTPSHandler(context=self.ctx))

    def request(self, method: str, path: str, *, body: bytes | None = None, headers: dict | None = None,
                timeout: float = 30.0) -> tuple[int, bytes]:
        h = {"Authorization": f"Bearer {self.token}", "User-Agent": "cpviz-agent/1",
             "Accept": "application/json"}
        h.update(headers or {})
        req = urllib.request.Request(self.base + path, data=body, method=method, headers=h)
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                return resp.status, resp.read(MAX_RESPONSE + 1)
        except urllib.error.HTTPError as e:
            data = e.read(64 * 1024) if e.fp else b""
            return e.code, data

    def lease(self, engine_version: str, toolchain: str, wait_s: float) -> dict | None:
        body = json.dumps({"engine_version": engine_version, "toolchain": toolchain, "wait_s": wait_s}).encode()
        status, data = self.request("POST", "/internal/v1/lease", body=body,
                                    headers={"Content-Type": "application/json"}, timeout=wait_s + 20)
        if status == 204:
            return None
        if status == 200:
            if len(data) > MAX_RESPONSE:
                raise ValueError("việc API giao quá lớn")
            job = json.loads(data)
            if not isinstance(job, dict):
                raise ValueError("phản hồi lease không hợp lệ")
            return job
        if status == 401:
            raise AuthError(_err(data))
        if status == 409:
            raise EngineMismatch(_err(data))
        raise OSError(f"lease: HTTP {status}: {_err(data)}")

    def heartbeat(self, job_id: str, lease_token: str) -> bool:
        status, _ = self.request("POST", f"/internal/v1/jobs/{job_id}/heartbeat",
                                 headers={"X-Lease-Token": lease_token}, timeout=15)
        if status == 409:
            return False
        if status not in (200, 204):
            raise OSError(f"heartbeat: HTTP {status}")
        return True

    def submit(self, job_id: str, lease_token: str, payload: bytes) -> None:
        status, data = self.request("PUT", f"/internal/v1/jobs/{job_id}/result", body=payload,
                                    headers={"X-Lease-Token": lease_token, "Content-Type": "application/json",
                                             "Content-Encoding": "gzip"}, timeout=120)
        if status in (200, 204):
            return
        if status == 409:
            raise LeaseLost(_err(data))
        if status == 401:
            raise AuthError(_err(data))
        if 400 <= status < 500:
            # API từ chối hẳn (413, 400...): gửi lại cũng vô ích
            raise LeaseLost(f"HTTP {status}: {_err(data)}")
        raise OSError(f"result: HTTP {status}: {_err(data)}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401
        return None


def _err(data: bytes) -> str:
    try:
        e = json.loads(data).get("error", {})
        return f"{e.get('code')}: {e.get('message')}" + (f" (expected {e['expected']})" if "expected" in e else "")
    except Exception:  # noqa: BLE001
        return data[:200].decode(errors="replace")


def build_envelope(result: dict, toolchain: str) -> bytes:
    env = {"version": ENVELOPE_VERSION, "status": result.get("status"), "trace": result.get("trace"),
           "trace_error": result.get("trace_error"), "program_stdout": result.get("program_stdout") or "",
           "engine_stderr": (result.get("engine_stderr") or "")[-4000:], "sandbox": result.get("sandbox"),
           "toolchain": toolchain}
    if result.get("reason"):
        env["reason"] = str(result["reason"])[:300]
    try:
        raw = json.dumps(env, ensure_ascii=False, allow_nan=False).encode()
    except ValueError:
        # trace có NaN/Infinity (engine không bao giờ ghi): báo lỗi engine thay vì gửi JSON hỏng
        env.update(status="engine_error", trace=None, trace_error="trace chứa NaN/Infinity")
        raw = json.dumps(env, ensure_ascii=False, allow_nan=False).encode()
    return gzip.compress(raw, compresslevel=6)


class Agent:
    def __init__(self, cfg: AgentConfig, client: ApiClient | None = None) -> None:
        self.cfg = cfg
        self.client = client or ApiClient(cfg)
        self.stop = threading.Event()
        self.engine_version = engine_fingerprint(cfg.engine_dir)
        self.toolchain = toolchain_id()
        self.jobs_done = 0
        self._lock = threading.Lock()

    # ------------------------------------------------------------- vòng chính
    def run(self, install_signals: bool = True) -> None:
        if install_signals:
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, lambda *_: self.request_stop())
        log.info("agent: API %s, engine %s, %d slot, %s", self.cfg.api_url, self.engine_version,
                 self.cfg.slots, self.toolchain)
        self._cleanup()
        threads = [threading.Thread(target=self._slot, args=(i,), name=f"slot-{i}", daemon=True)
                   for i in range(self.cfg.slots)]
        for t in threads:
            t.start()
        next_cleanup = time.monotonic() + self.cfg.cleanup_interval_s
        while not self.stop.wait(1.0):
            if time.monotonic() >= next_cleanup:
                self._cleanup()
                next_cleanup = time.monotonic() + self.cfg.cleanup_interval_s
        for t in threads:
            t.join(timeout=60)
        log.info("agent dừng sau %d việc", self.jobs_done)

    def request_stop(self) -> None:
        if not self.stop.is_set():
            log.info("nhận tín hiệu dừng: không nhận việc mới, chạy nốt việc đang dở")
            self.stop.set()

    def _cleanup(self) -> None:
        try:
            removed = cleanup_stale()
            if any(removed.values()):
                log.warning("dọn phần sót lại: %s", removed)
        except Exception:  # noqa: BLE001
            log.exception("cleanup_stale lỗi")

    def _slot(self, i: int) -> None:
        uid = self.cfg.slot_uid_base + i
        backoff = 1.0
        while not self.stop.is_set():
            try:
                job = self.client.lease(self.engine_version, self.toolchain, self.cfg.lease_wait_s)
                backoff = 1.0
                if job is not None:
                    self.process(job, uid=uid)
                continue
            except AuthError as e:
                log.error("token worker bị từ chối (%s): kiểm tra CPVIZ_WORKER_TOKEN", e)
                wait = 60.0
            except EngineMismatch as e:
                log.error("engine của worker khác API (%s): cần cập nhật ảnh worker", e)
                wait = 60.0
            except Exception as e:  # noqa: BLE001  (mạng, API khởi động lại, JSON hỏng...)
                log.warning("slot %d: lỗi khi hỏi việc: %s", i, e)
                wait = backoff
                backoff = min(backoff * 2, 30.0)
            self.stop.wait(wait * (0.8 + 0.4 * random.random()))

    # ------------------------------------------------------------- một việc
    def process(self, job: dict, *, uid: int = 65534) -> None:
        job_id, token = str(job.get("job_id", "")), str(job.get("lease_token", ""))
        code, stdin, std = job.get("code"), job.get("stdin", ""), job.get("std", "gnu++17")
        if not job_id or not token:
            log.error("việc không có job_id/lease_token, bỏ qua")
            return
        lost = threading.Event()
        done = threading.Event()
        hb = threading.Thread(target=self._heartbeat, args=(job_id, token, done, lost), daemon=True,
                              name=f"hb-{job_id[:8]}")
        hb.start()
        t0 = time.monotonic()
        try:
            if std not in STD_ALLOWED or not isinstance(code, str) or not isinstance(stdin, str):
                result = {"status": "rejected", "reason": "chuẩn C++ hoặc dữ liệu việc không hợp lệ",
                          "trace": None, "program_stdout": "", "engine_stderr": "", "sandbox": None}
            else:
                result = run_trace_job(code, stdin, engine_dir=self.cfg.engine_dir, extra_args=["--std", std],
                                       uid=uid, require_cgroup=self.cfg.require_cgroup, **self.cfg.jail_kw)
        except Exception as e:  # noqa: BLE001
            log.exception("run_trace_job lỗi")
            result = {"status": "sandbox_error", "trace": None, "trace_error": f"agent: {type(e).__name__}",
                      "program_stdout": "", "engine_stderr": "", "sandbox": None}
        finally:
            done.set()
        if lost.is_set():
            log.warning("việc %s: mất lease trong lúc chạy, bỏ kết quả", job_id)
            return
        payload = build_envelope(result, self.toolchain)
        for attempt in range(4):
            try:
                self.client.submit(job_id, token, payload)
                with self._lock:
                    self.jobs_done += 1
                log.info("việc %s: %s trong %.1f s", job_id, result.get("status"), time.monotonic() - t0)
                return
            except LeaseLost as e:
                log.warning("việc %s: API không nhận kết quả (%s)", job_id, e)
                return
            except Exception as e:  # noqa: BLE001
                log.warning("việc %s: gửi kết quả lỗi (%s), thử lại", job_id, e)
                time.sleep(min(2 ** attempt, 10))
        log.error("việc %s: không gửi được kết quả, API sẽ giao lại sau khi lease hết hạn", job_id)

    def _heartbeat(self, job_id: str, token: str, done: threading.Event, lost: threading.Event) -> None:
        while not done.wait(HEARTBEAT_S):
            try:
                if not self.client.heartbeat(job_id, token):
                    lost.set()
                    return
            except Exception as e:  # noqa: BLE001
                log.warning("heartbeat %s lỗi: %s", job_id, e)


def main() -> int:
    logging.basicConfig(level=os.environ.get("CPVIZ_LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(threadName)s: %(message)s")
    Agent(AgentConfig.from_env()).run()
    return 0
