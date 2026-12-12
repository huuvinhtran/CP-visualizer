"""Chạy engine trace (biên dịch + gdb) trên code người dùng, bên trong jail.

Toàn bộ engine (g++, gdb, tracer Python) chạy TRONG jail cùng code người dùng, nên
trace.json đi ra là dữ liệu không tin cậy: chỉ parse JSON có giới hạn, rồi kiểm tra bằng
validate_trace của engine (engine/cpviz_engine/schema.py) ngay sau khi ra khỏi jail. API
vẫn phải kiểm tra lại ở phía nó (ranh giới tin cậy là API, không phải worker).

Engine mặc định: biến môi trường CPVIZ_ENGINE_DIR / CPVIZ_ENGINE_ENTRY (ảnh Docker đặt
sẵn), nếu không có thì tìm engine/cpviz_engine trong repo, cuối cùng là smoke_engine/.
"""
from __future__ import annotations

import importlib.util
import json
import os

from .jail import run_in_jail
from .limits import TRACE_LIMITS, Limits

MAX_CODE_BYTES = 64 * 1024
MAX_STDIN_BYTES = 64 * 1024      # phạm vi MVP: input nhỏ (docs/mvp-scope.md)
MAX_TRACE_BYTES = 16 * 1024 * 1024

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # sandbox/ hoặc /opt/cpviz
SMOKE_ENGINE = os.path.join(_HERE, "smoke_engine")


def _default_engine() -> tuple[str, str]:
    env = os.environ.get("CPVIZ_ENGINE_DIR")
    if env:
        return env, os.environ.get("CPVIZ_ENGINE_ENTRY", "trace_cpp.py")
    for cand in (os.path.join(_HERE, "engine"),
                 os.path.join(os.path.dirname(_HERE), "engine", "cpviz_engine")):
        if os.path.isfile(os.path.join(cand, "trace_cpp.py")):
            return cand, "trace_cpp.py"
    return SMOKE_ENGINE, "smoke_trace.py"


DEFAULT_ENGINE, DEFAULT_ENTRY = _default_engine()


def _load_validator(engine_dir: str):
    """validate_trace từ schema.py của engine (nạp theo đường dẫn, không cần package)."""
    path = os.path.join(engine_dir, "schema.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("cpviz_engine_schema", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.validate_trace


def normalize_newlines(text: str) -> str:
    """Đổi CRLF và CR đơn lẻ thành LF.

    Engine đọc code và input ở chế độ text của Python (universal newlines), g++ cũng coi
    CR là xuống dòng. Nếu không chuẩn hoá trước, code dán từ Windows có trace["code"]
    khác code đã gửi nên bị coi là trace giả (invalid_trace). API phải gọi hàm này trên
    code và input trước khi lưu và trước khi tự kiểm tra lại trace.
    """
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _rejected(reason: str) -> dict:
    return {"status": "rejected", "reason": reason, "trace": None, "trace_error": None,
            "program_stdout": "", "engine_stderr": "", "sandbox": None}


def run_trace_job(code: str, stdin: str = "", *, engine_dir: str | None = None,
                  entry: str | None = None, extra_args: list[str] | None = None,
                  limits: Limits = TRACE_LIMITS, validate: bool = True, **jail_kw) -> dict:
    """Biên dịch + trace `code` với `stdin` trong jail.

    status: ok (có trace) | memory_limit (tràn bộ nhớ; có thể kèm trace một phần) |
    rejected (code/input quá lớn hoặc không hợp lệ, chưa chạy) | invalid_trace |
    engine_error | sandbox_error | timeout | cpu_limit | output_limit | runtime_error.
    Kết quả của chương trình (chạy xong, lỗi dịch, lỗi khi chạy...) nằm ở trace["status"].
    """
    if engine_dir is None:
        engine_dir, entry = DEFAULT_ENGINE, entry or DEFAULT_ENTRY
    entry = entry or "trace_cpp.py"
    if not isinstance(code, str) or not isinstance(stdin, str):
        return _rejected("code và input phải là chuỗi")
    code, stdin = normalize_newlines(code), normalize_newlines(stdin)
    try:
        code_b, stdin_b = code.encode(), stdin.encode()
    except UnicodeEncodeError:
        # JSON cho phép "\ud800" (nửa cặp surrogate) nhưng đó không phải ký tự Unicode hợp lệ.
        return _rejected("code hoặc input chứa ký tự Unicode không hợp lệ")
    if len(code_b) > MAX_CODE_BYTES:
        return _rejected(f"code quá {MAX_CODE_BYTES // 1024} KiB")
    if len(stdin_b) > MAX_STDIN_BYTES:
        return _rejected(f"input quá {MAX_STDIN_BYTES // 1024} KiB")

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

    if trace is not None and validate:
        validator = _load_validator(engine_dir)
        if validator is not None:
            errs = validator(trace, code=code, stdin=stdin)
            if errs:
                trace, trace_error = None, "trace.json không hợp lệ: " + "; ".join(errs[:3])

    if res.verdict in ("infra_error", "setup_error"):
        status = "sandbox_error"
    elif res.oom_killed:
        # OOM killer của cgroup giết chương trình (hoặc gdb/tracer). Tracer chỉ thấy "bị dừng
        # đột ngột", nên báo rõ ở đây; trace một phần (nếu có) vẫn trả về để xem tới đâu.
        status = "memory_limit"
    elif trace is not None:
        status = "ok"
    elif trace_error and trace_error.startswith("trace.json không hợp lệ"):
        status = "invalid_trace"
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
