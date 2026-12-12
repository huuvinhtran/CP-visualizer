"""Chạy engine trace (biên dịch + gdb) trên code người dùng, bên trong jail.

Toàn bộ engine (g++, gdb, tracer Python) chạy TRONG jail cùng code người dùng, nên
trace.json đi ra là dữ liệu không tin cậy: chỉ parse JSON có giới hạn, rồi kiểm tra
schema (bước 2) trước khi lưu hoặc gửi cho frontend.
"""
from __future__ import annotations

import json
import os

from .jail import run_in_jail
from .limits import TRACE_LIMITS, Limits

MAX_CODE_BYTES = 64 * 1024
MAX_STDIN_BYTES = 1 * 1024 * 1024
MAX_TRACE_BYTES = 16 * 1024 * 1024

DEFAULT_ENGINE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "smoke_engine")


def run_trace_job(code: str, stdin: str = "", *, engine_dir: str = DEFAULT_ENGINE,
                  entry: str = "smoke_trace.py", extra_args: list[str] | None = None,
                  limits: Limits = TRACE_LIMITS, **jail_kw) -> dict:
    code_b, stdin_b = code.encode(), stdin.encode()
    if len(code_b) > MAX_CODE_BYTES:
        return {"status": "rejected", "reason": f"code quá {MAX_CODE_BYTES // 1024} KiB"}
    if len(stdin_b) > MAX_STDIN_BYTES:
        return {"status": "rejected", "reason": "input quá 1 MiB"}

    argv = ["python3", "-B", f"/engine/{entry}", "/box/main.cpp",
            "--input", "/box/input.txt", "--out", "/box/trace.json", *(extra_args or [])]
    res = run_in_jail(argv, files={"main.cpp": code_b, "input.txt": stdin_b},
                      outputs={"trace.json": MAX_TRACE_BYTES, "program_stdout.txt": 64 * 1024},
                      ro_binds=[(engine_dir, "/engine")], limits=limits, **jail_kw)

    trace, trace_error = None, None
    raw = res.outputs.get("trace.json")
    if raw is not None and res.output_issues.get("trace.json") != "truncated":
        try:
            trace = json.loads(raw)
            if not isinstance(trace, dict):
                trace, trace_error = None, "trace.json không phải object"
        except (ValueError, RecursionError) as e:
            trace_error = f"trace.json hỏng: {str(e)[:200]}"
    elif raw is not None:
        trace_error = "trace.json vượt giới hạn kích thước"

    if res.verdict in ("infra_error", "setup_error"):
        status = "sandbox_error"
    elif trace is not None:
        status = "ok"
    elif res.verdict == "ok":
        status = "engine_error"
    else:
        status = res.verdict  # timeout / memory_limit / cpu_limit / output_limit / runtime_error

    return {
        "status": status,
        "trace": trace,
        "trace_error": trace_error,
        "program_stdout": res.outputs.get("program_stdout.txt", b"").decode(errors="replace"),
        "engine_stderr": res.stderr.decode(errors="replace")[-4000:],
        "sandbox": res.summary(),
    }
