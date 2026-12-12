#!/usr/bin/env python3
"""
trace_cpp.py — Ghi lại từng bước chạy của một chương trình C++ (kiểu bài CP).

    python3 trace_cpp.py solution.cpp --input input.txt --out trace.json

Cách hoạt động: chỉnh nhẹ code kiểu CP (preprocess.py, giữ nguyên số dòng), biên dịch với
g++ -g -O0, chạy dưới gdb (Python API) với breakpoint ở mọi dòng của file người dùng (thư
viện chuẩn chạy tốc độ thật), ghi call stack + biến cục bộ + biến toàn cục + stdout ở mỗi
bước. Có giới hạn thời gian (--time-limit): quá hạn thì trả trace một phần kèm dòng đang
chạy. Định dạng kết quả: engine/README.md và engine/cpviz_engine/schema/trace-v1.schema.json.

Trong sandbox (sandbox/cpviz_sandbox/job.py) đây là điểm vào; ngoài trace.json còn ghi
program_stdout.txt cạnh nó.

Yêu cầu: g++, gdb (có Python). Không cần mạng.
CẢNH BÁO: chương trình được chạy thật — chỉ dùng với code tin cậy
hoặc trong sandbox (Docker/isolate) khi đưa lên server.
"""
import argparse
import json
import re
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # chạy như script trong sandbox: import được module cùng thư mục
from preprocess import prepare  # noqa: E402

FORMAT_VERSION = 1

# Chèn vào trước code người dùng (-include):
# - stdout không bị đệm, nhờ vậy biết được output xuất hiện ở bước nào;
# - freopen(...) trả lại luồng cũ: bài kiểu Themis/VNOI mở file tên cố định, còn
#   visualizer đưa input qua stdin và đọc output từ stdout.
PREAMBLE = r"""
#include <cstdio>
#include <iostream>
namespace cpviz_detail {
struct Unbuffer {
    Unbuffer() { std::setvbuf(stdout, nullptr, _IONBF, 0); std::cout.setf(std::ios::unitbuf); }
};
static Unbuffer cpviz_unbuffer_instance;
inline std::FILE* keep_stream(const char*, const char*, std::FILE* stream) { return stream; }
}
#define freopen(name, mode, stream) ::cpviz_detail::keep_stream((name), (mode), (stream))
"""


def compile_source(src, workdir, std="c++17"):
    preamble = os.path.join(workdir, "cpviz_preamble.hpp")
    with open(preamble, "w") as f:
        f.write(PREAMBLE)
    binary = os.path.join(workdir, "prog")
    cmd = ["g++", f"-std={std}", "-g", "-O0", "-fno-omit-frame-pointer",
           "-include", preamble, src, "-o", binary]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return binary, preamble, r


def trace_code(code, input_text="", **kw):
    """Trace mã nguồn dạng chuỗi (API dùng cho backend): ghi ra file tạm rồi gọi trace_file."""
    workdir = tempfile.mkdtemp(prefix="cpviz_src_")
    src = os.path.join(workdir, "main.cpp")
    with open(src, "w") as f:
        f.write(code)
    return trace_file(src, input_text, **kw)


def _partial_steps(path, limit_bytes=16 * 1024 * 1024):
    """Đọc các bước tracer đã ghi dần (JSON lines) khi gdb bị dừng giữa chừng."""
    steps = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not line.endswith("\n"):
                    break  # dòng cuối đang ghi dở
                steps.append(json.loads(line))
    except (OSError, ValueError):
        pass
    return steps


def trace_file(src, input_text="", max_steps=3000, max_elems=64, timeout=None, std="c++17",
               time_limit_s=10.0):
    """Trace một file C++. `time_limit_s`: thời gian chạy tối đa của chương trình dưới gdb
    (luồng canh giờ trong tracer); `timeout`: hạn cứng cho cả tiến trình gdb."""
    src = os.path.realpath(src)
    with open(src, encoding="utf-8", errors="replace") as f:
        code = f.read()
    workdir = tempfile.mkdtemp(prefix="cpviz_")
    prepared, notes = prepare(code)
    build_src = os.path.join(workdir, "main.cpp")
    with open(build_src, "w", encoding="utf-8") as f:
        f.write(prepared)
    binary, preamble, comp = compile_source(build_src, workdir, std)
    base = {"version": FORMAT_VERSION, "source_path": os.path.basename(src), "code": code,
            "input": input_text, "notes": notes}
    empty = {"steps": [], "stdout": "", "exit_code": None}
    if comp.returncode != 0:
        msg = comp.stderr.replace(build_src, "main.cpp")[-4000:]
        return {**base, **empty, "status": "compile_error", "error": msg}

    input_file = os.path.join(workdir, "input.txt")
    with open(input_file, "w", encoding="utf-8") as f:
        f.write(input_text)
    cfg = {
        "source": build_src,
        "input_file": input_file,
        "stdout_file": os.path.join(workdir, "stdout.txt"),
        "trace_out": os.path.join(workdir, "trace.json"),
        "progress_out": os.path.join(workdir, "steps.jsonl"),
        "preamble": preamble,
        "max_steps": max_steps,
        "max_elems": max_elems,
        "time_limit_s": time_limit_s,
    }
    cfg_path = os.path.join(workdir, "config.json")
    with open(cfg_path, "w") as f:
        json.dump(cfg, f)

    env = dict(os.environ, CPVIZ_CONFIG=cfg_path)
    cmd = ["gdb", "-q", "-batch", "-nx", "-x", os.path.join(HERE, "gdb_tracer.py"), binary]
    hard = timeout if timeout is not None else time_limit_s + 12  # < 30 s của sandbox
    stderr_tail = ""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=hard, env=env)
        gdb_log = (r.stderr or r.stdout)[-4000:]
        stderr_tail = (r.stderr or "")[-8000:]
    except subprocess.TimeoutExpired:
        gdb_log = f"gdb quá {hard:g}s"
    if not os.path.exists(cfg["trace_out"]):
        steps = _partial_steps(cfg["progress_out"])
        status = "timeout" if gdb_log.startswith("gdb quá") else "tracer_error"
        return {**base, **empty, "status": status, "steps": steps,
                "error": gdb_log if status == "tracer_error" else
                f"Tracer bị dừng sau {hard:g} giây; giữ lại {len(steps)} bước đã ghi."}
    with open(cfg["trace_out"], encoding="utf-8") as f:
        result = json.load(f)
    _add_abort_reason(result, stderr_tail)
    return {**base, **result}


_THROW_RE = re.compile(r"terminate called after throwing an instance of '([^'\n]{1,120})'\s*\n\s*what\(\):\s*([^\n]{0,300})")
_ASSERT_RE = re.compile(r"Assertion [`']([^\n]{1,200})' failed")


def _add_abort_reason(result, stderr_tail):
    """SIGABRT chỉ nói "chương trình tự dừng". Lý do thật (ngoại lệ nào, assert nào) nằm ở
    stderr của chương trình, mà chương trình chạy dưới gdb nên stderr đó lẫn trong stderr của gdb."""
    err = result.get("error") or ""
    if result.get("status") != "runtime_error" or "SIGABRT" not in err:
        return
    m = _THROW_RE.search(stderr_tail)
    if m:
        reason = f"ngoại lệ {m.group(1)}" + (f": {m.group(2).strip()}" if m.group(2).strip() else "")
    else:
        m = _ASSERT_RE.search(stderr_tail)
        if not m:
            return
        reason = f"assert sai: {m.group(1)}"
    new = f"{err}. Lý do: {reason}"[:1000]
    for st in result.get("steps", [])[-1:]:
        if st.get("error") == err:
            st["error"] = new
    result["error"] = new


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--input", help="file chứa stdin cho chương trình")
    ap.add_argument("--out", default="trace.json")
    ap.add_argument("--max-steps", type=int, default=3000)
    ap.add_argument("--max-elems", type=int, default=64)
    ap.add_argument("--std", default="c++17")
    ap.add_argument("--time-limit", type=float, default=10.0,
                    help="giây chạy tối đa dưới gdb trước khi dừng và trả trace một phần")
    args = ap.parse_args()
    input_text = open(args.input, encoding="utf-8", errors="replace").read() if args.input else ""
    result = trace_file(args.source, input_text, args.max_steps, args.max_elems, std=args.std,
                        time_limit_s=args.time_limit)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)
    # sandbox/ lấy stdout của chương trình từ file này (cạnh trace.json)
    with open(os.path.join(os.path.dirname(os.path.abspath(args.out)), "program_stdout.txt"),
              "w", encoding="utf-8") as f:
        f.write(result.get("stdout", ""))
    print(f"status={result['status']} steps={len(result['steps'])} -> {args.out}")
    if result.get("error"):
        print(result["error"], file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
