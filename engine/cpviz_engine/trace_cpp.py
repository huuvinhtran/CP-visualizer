#!/usr/bin/env python3
"""
trace_cpp.py — Ghi lại từng bước chạy của một chương trình C++ (kiểu bài CP).

    python3 trace_cpp.py solution.cpp --input input.txt --out trace.json

Cách hoạt động: biên dịch với g++ -g -O0, chạy dưới gdb (Python API),
bước từng dòng trong file của người dùng (bỏ qua thư viện chuẩn), ghi
call stack + biến cục bộ + biến toàn cục + stdout sau mỗi bước.

Yêu cầu: g++, gdb (có Python). Không cần mạng.
CẢNH BÁO: chương trình được chạy thật — chỉ dùng với code tin cậy
hoặc trong sandbox (Docker/isolate) khi đưa lên server.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# Chèn vào trước code người dùng (-include) để stdout không bị đệm,
# nhờ vậy biết được output xuất hiện ở bước nào.
PREAMBLE = r"""
#include <cstdio>
#include <iostream>
namespace cpviz_detail {
struct Unbuffer {
    Unbuffer() { std::setvbuf(stdout, nullptr, _IONBF, 0); std::cout.setf(std::ios::unitbuf); }
};
static Unbuffer cpviz_unbuffer_instance;
}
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


def trace_file(src, input_text="", max_steps=3000, max_elems=64, timeout=60, std="c++17"):
    src = os.path.realpath(src)
    with open(src) as f:
        code = f.read()
    workdir = tempfile.mkdtemp(prefix="cpviz_")
    binary, preamble, comp = compile_source(src, workdir, std)
    base = {"source_path": os.path.basename(src), "code": code, "input": input_text}
    if comp.returncode != 0:
        return {**base, "status": "compile_error", "error": comp.stderr[-4000:], "steps": [], "stdout": ""}

    input_file = os.path.join(workdir, "input.txt")
    with open(input_file, "w") as f:
        f.write(input_text)
    cfg = {
        "source": src,
        "input_file": input_file,
        "stdout_file": os.path.join(workdir, "stdout.txt"),
        "trace_out": os.path.join(workdir, "trace.json"),
        "preamble": preamble,
        "max_steps": max_steps,
        "max_elems": max_elems,
    }
    cfg_path = os.path.join(workdir, "config.json")
    with open(cfg_path, "w") as f:
        json.dump(cfg, f)

    env = dict(os.environ, CPVIZ_CONFIG=cfg_path)
    cmd = ["gdb", "-q", "-batch", "-nx", "-x", os.path.join(HERE, "gdb_tracer.py"), binary]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {**base, "status": "timeout", "error": f"gdb quá {timeout}s", "steps": [], "stdout": ""}
    if not os.path.exists(cfg["trace_out"]):
        return {**base, "status": "tracer_error", "error": (r.stderr or r.stdout)[-4000:], "steps": [], "stdout": ""}
    with open(cfg["trace_out"]) as f:
        result = json.load(f)
    return {**base, **result}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--input", help="file chứa stdin cho chương trình")
    ap.add_argument("--out", default="trace.json")
    ap.add_argument("--max-steps", type=int, default=3000)
    ap.add_argument("--max-elems", type=int, default=64)
    ap.add_argument("--std", default="c++17")
    args = ap.parse_args()
    input_text = open(args.input).read() if args.input else ""
    result = trace_file(args.source, input_text, args.max_steps, args.max_elems, std=args.std)
    with open(args.out, "w") as f:
        json.dump(result, f, ensure_ascii=False)
    print(f"status={result['status']} steps={len(result['steps'])} -> {args.out}")
    if result.get("error"):
        print(result["error"], file=sys.stderr)
    return 0 if result["status"] in ("finished", "step_limit") else 1


if __name__ == "__main__":
    sys.exit(main())
