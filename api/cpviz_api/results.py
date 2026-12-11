"""Nhận kết quả worker gửi về: dữ liệu KHÔNG tin cậy.

Worker chạy code người dùng (và gdb, tracer) trong jail; nếu jail bị vượt, kẻ tấn công điều
khiển hoàn toàn những gì worker gửi. Vì vậy, theo thứ tự:
 1. trần byte của body đã nén (FastAPI `max_body_size`, 16 MiB) và trần sau giải nén (17 MiB,
    giải nén từng khúc nên bomb giải nén dừng ngay khi vượt);
 2. parse JSON chặt: từ chối NaN/Infinity và số nguyên ngoài ±(2^53 − 1) (trình duyệt làm tròn
    chúng; engine luôn ghi số lớn dạng chuỗi), lồng quá sâu → từ chối;
 3. phong bì: chỉ các trường đã biết, đúng kiểu, có trần độ dài;
 4. `validate_trace` của engine với code/input CỦA API (không tin bản trong trace);
 5. lưu trace dạng gzip (khoá SHA-256 của JSON chuẩn hoá), cập nhật lượt chạy có điều kiện
    lease token còn đúng.
Bước 2–4 chạy trong thread để không chặn event loop (trace 12 MB ~0,3 s).
"""
from __future__ import annotations

import gzip
import json
import zlib
from dataclasses import dataclass

from .errors import ApiError
from .runs import CACHEABLE_TRACE_STATUSES
from .util import sha256_hex

MAX_SAFE_INT = 2 ** 53 - 1
ENVELOPE_VERSION = 1

# status của run_trace_job (sandbox/README.md)
JOB_STATUSES = {"ok", "memory_limit", "rejected", "invalid_trace", "timeout", "cpu_limit", "output_limit",
                "runtime_error", "engine_error", "sandbox_error"}
STATUSES_WITH_TRACE = {"ok", "memory_limit"}
RETRYABLE = {"sandbox_error"}
ENVELOPE_KEYS = {"version", "status", "trace", "trace_error", "program_stdout", "engine_stderr",
                 "sandbox", "toolchain", "reason"}
# JailResult.summary() của sandbox; output_issues (dict) bị bỏ vì chỉ giữ giá trị vô hướng
SANDBOX_KEYS = {"verdict", "exit_code", "wall_s", "cpu_s", "mem_peak_mb", "oom_killed", "cgroup",
                "stdout_truncated", "setup_error", "infra_error"}


def jsonb_safe(obj):
    """Postgres không lưu được ký tự NUL trong text/JSONB (một chương trình hợp lệ vẫn có thể in
    byte 0 ra stdout). Thay NUL bằng U+FFFD trong mọi chuỗi (cả khoá) trước khi lưu vào cột
    text/JSONB. Trace đầy đủ lưu dạng gzip nên giữ nguyên byte 0."""
    if isinstance(obj, str):
        return obj.replace("\x00", "\ufffd") if "\x00" in obj else obj
    if isinstance(obj, list):
        return [jsonb_safe(x) for x in obj]
    if isinstance(obj, dict):
        return {jsonb_safe(k): jsonb_safe(v) for k, v in obj.items()}
    return obj


class ResultRejected(Exception):
    """Kết quả hỏng/giả: lượt chạy kết thúc với invalid_trace, worker bị ghi một lỗi."""


def decompress_capped(data: bytes, limit: int) -> bytes:
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)  # chỉ nhận định dạng gzip
    out = bytearray()
    try:
        chunk = d.decompress(data, limit + 1 - len(out))
        out += chunk
        while d.unconsumed_tail and len(out) <= limit:
            out += d.decompress(d.unconsumed_tail, limit + 1 - len(out))
    except zlib.error as e:
        raise ApiError(400, "bad_gzip", "Body gzip hỏng") from e
    if len(out) > limit:
        raise ApiError(413, "result_too_large", "Kết quả sau giải nén vượt giới hạn")
    if not d.eof:
        raise ApiError(400, "bad_gzip", "Body gzip bị cắt cụt")
    return bytes(out)


def _reject_constant(name: str):
    raise ValueError(f"không chấp nhận {name}")


def _safe_int(s: str) -> int:
    if len(s) > 17:
        raise ValueError("số nguyên quá lớn")
    v = int(s)
    if not -MAX_SAFE_INT <= v <= MAX_SAFE_INT:
        raise ValueError("số nguyên ngoài ±(2^53 − 1)")
    return v


def strict_json_loads(raw: bytes):
    try:
        return json.loads(raw, parse_constant=_reject_constant, parse_int=_safe_int)
    except RecursionError as e:
        raise ResultRejected("JSON lồng quá sâu") from e
    except (ValueError, UnicodeDecodeError) as e:
        raise ResultRejected(f"JSON không hợp lệ: {str(e)[:200]}") from e


def _str_or_none(env: dict, key: str, limit: int) -> str | None:
    v = env.get(key)
    if v is None:
        return None
    if not isinstance(v, str):
        raise ResultRejected(f"{key} phải là chuỗi")
    return v[:limit]


@dataclass
class ParsedResult:
    status: str
    trace: dict | None
    trace_json: bytes | None          # JSON chuẩn hoá của trace (để băm + gzip)
    trace_error: str | None
    program_stdout: str
    engine_stderr: str
    sandbox: dict | None
    toolchain: str | None


def parse_envelope(raw: bytes) -> ParsedResult:
    env = strict_json_loads(raw)
    if not isinstance(env, dict):
        raise ResultRejected("phong bì không phải object")
    unknown = set(env) - ENVELOPE_KEYS
    if unknown:
        raise ResultRejected(f"trường lạ: {sorted(unknown)[:5]}")
    if env.get("version") != ENVELOPE_VERSION:
        raise ResultRejected("version phong bì không đúng")
    status = env.get("status")
    if status not in JOB_STATUSES:
        raise ResultRejected("status không hợp lệ")
    trace = env.get("trace")
    if trace is not None and not isinstance(trace, dict):
        raise ResultRejected("trace phải là object hoặc null")
    if trace is not None and status not in STATUSES_WITH_TRACE:
        raise ResultRejected(f"status {status} không được kèm trace")
    if status == "ok" and trace is None:
        raise ResultRejected("status ok mà không có trace")
    sandbox = env.get("sandbox")
    if sandbox is not None:
        if not isinstance(sandbox, dict):
            raise ResultRejected("sandbox phải là object")
        sandbox = {k: v for k, v in sandbox.items()
                   if k in SANDBOX_KEYS and (v is None or isinstance(v, (int, float, bool, str)))
                   and (not isinstance(v, str) or len(v) <= 100)}
    trace_json = None
    if trace is not None:
        trace_json = json.dumps(trace, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    return ParsedResult(
        status=status, trace=trace, trace_json=trace_json,
        trace_error=_str_or_none(env, "trace_error", 500),
        program_stdout=_str_or_none(env, "program_stdout", 64 * 1024) or "",
        engine_stderr=_str_or_none(env, "engine_stderr", 4000) or "",
        sandbox=sandbox, toolchain=jsonb_safe(_str_or_none(env, "toolchain", 200)),
    )


def _top_lines(line_counts: dict, n: int = 5) -> list[list[int]]:
    items = []
    for k, v in line_counts.items():
        try:
            items.append((int(v), int(k)))
        except (TypeError, ValueError):
            continue
    items.sort(reverse=True)
    return [[line, count] for count, line in items[:n]]


@dataclass
class Outcome:
    result_status: str
    trace_status: str | None
    result_meta: dict
    cacheable: bool
    trace_json: bytes | None
    retry: bool = False


def evaluate(parsed: ParsedResult, *, code: str, stdin: str, validate) -> Outcome:
    """Quyết định kết quả cuối của lượt chạy từ phong bì đã parse (gọi trong thread)."""
    meta: dict = {}
    if parsed.sandbox:
        meta["sandbox"] = parsed.sandbox
    if parsed.engine_stderr:
        meta["engine_stderr"] = parsed.engine_stderr[-2000:]   # chỉ để chẩn đoán, không trả ra ngoài
    if parsed.trace_error:
        meta["trace_error"] = parsed.trace_error

    trace = parsed.trace
    if trace is not None:
        errs = validate(trace, code, stdin)
        if errs:
            raise ResultRejected("trace không hợp lệ: " + "; ".join(errs[:3]))
        meta.update({
            "error": (trace.get("error") or None) and str(trace["error"])[:4000],
            "exit_code": trace.get("exit_code"),
            "stopped_line": trace.get("stopped_line"),
            "steps": len(trace.get("steps") or []),
            "stdout_truncated": bool(trace.get("stdout_truncated")),
            "elapsed_s": trace.get("elapsed_s"),
            "notes": [str(n)[:300] for n in (trace.get("notes") or [])[:10]],
            "line_counts_top": _top_lines(trace.get("line_counts") or {}),
        })
        tstatus = trace.get("status")
    else:
        tstatus = None
        meta["program_stdout"] = parsed.program_stdout

    status = parsed.status
    if status == "invalid_trace":
        # worker tự phát hiện trace hỏng: không phải lỗi của worker
        return Outcome("invalid_trace", None, jsonb_safe(meta), False, None)
    cacheable = (status == "ok" and tstatus in CACHEABLE_TRACE_STATUSES) or status == "memory_limit"
    return Outcome(status, tstatus, jsonb_safe(meta), cacheable, parsed.trace_json, retry=status in RETRYABLE)


def gzip_trace(trace_json: bytes) -> tuple[str, bytes]:
    return sha256_hex(trace_json), gzip.compress(trace_json, compresslevel=6, mtime=0)
