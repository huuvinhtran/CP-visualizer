"""Cầu nối tới engine (engine/cpviz_engine): kiểm tra trace, dấu vân tay, nhận diện kỹ thuật.

Không `import cpviz_engine` trong tiến trình API: __init__ của package nạp trace_cpp, vốn sửa
sys.path. Thay vào đó nạp schema.py và version.py theo đường dẫn (giống sandbox/job.py).

Nhận diện kỹ thuật (detect) là phân tích tĩnh trên code KHÔNG tin cậy, nên chạy trong tiến
trình con có giới hạn CPU, RAM và thời gian thực (_detect_runner.py): engine đã được gia cố
chống ReDoS, nhưng một luật mới viết sai không được phép làm treo API.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import sys

log = logging.getLogger("cpviz_api.engine")

RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_detect_runner.py")
MAX_DETECT_OUTPUT = 1024 * 1024


def _load(path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"không nạp được {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Engine:
    def __init__(self, engine_dir: str, *, detect_timeout_s: float = 5.0, detect_concurrency: int = 2,
                 detect_memory_mb: int = 512) -> None:
        self.dir = os.path.abspath(engine_dir)
        if not os.path.isfile(os.path.join(self.dir, "schema.py")):
            raise RuntimeError(f"CPVIZ_ENGINE_DIR không trỏ tới engine/cpviz_engine: {self.dir}")
        self._schema = _load(os.path.join(self.dir, "schema.py"), "cpviz_api_engine_schema")
        self._version = _load(os.path.join(self.dir, "version.py"), "cpviz_api_engine_version")
        self.fingerprint: str = self._version.engine_fingerprint(self.dir)
        self.detect_timeout_s = detect_timeout_s
        self.detect_memory_mb = detect_memory_mb
        self._sem = asyncio.Semaphore(detect_concurrency)

    def validate_trace(self, trace: object, code: str, stdin: str) -> list[str]:
        return self._schema.validate_trace(trace, code=code, stdin=stdin)

    async def detect(self, code: str) -> tuple[str, dict | None]:
        """("ok", kết quả) | ("timeout", None) | ("error", None)."""
        async with self._sem:
            return await self._detect(code)

    async def _detect(self, code: str) -> tuple[str, dict | None]:
        cpu = max(1, int(self.detect_timeout_s) + 1)
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, "-I", RUNNER, os.path.dirname(self.dir), str(cpu), str(self.detect_memory_mb),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE)
        except OSError as e:  # pragma: no cover
            log.error("không chạy được bộ nhận diện: %s", e)
            return "error", None
        try:
            out, err = await asyncio.wait_for(proc.communicate(code.encode("utf-8")), self.detect_timeout_s)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            log.warning("nhận diện quá %.1f s, bỏ qua", self.detect_timeout_s)
            return "timeout", None
        except asyncio.CancelledError:
            proc.kill()
            await proc.wait()
            raise
        if proc.returncode != 0 or len(out) > MAX_DETECT_OUTPUT:
            log.warning("bộ nhận diện lỗi (mã %s): %s", proc.returncode, err[-500:].decode(errors="replace"))
            return "error", None
        try:
            res = json.loads(out)
        except ValueError:
            return "error", None
        if not isinstance(res, dict) or not isinstance(res.get("techniques"), list):
            return "error", None
        return "ok", res
