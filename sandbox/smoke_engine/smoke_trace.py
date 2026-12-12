#!/usr/bin/env python3
"""Engine tối giản để kiểm thử sandbox — KHÔNG thay thế trace_cpp.py thật.

Cùng giao diện dòng lệnh với trace_cpp.py của bộ khởi đầu:
    python3 smoke_trace.py main.cpp --input input.txt --out trace.json
Biên dịch bằng g++ -g -O0, chạy dưới gdb, bước bằng `next` trong main và ghi
dòng + biến cục bộ. Dùng để chứng minh gdb/ptrace chạy được bên trong jail.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("--input", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-steps", type=int, default=300)
    args = ap.parse_args()

    workdir = os.path.dirname(os.path.abspath(args.out))
    binary = os.path.join(workdir, "prog")
    cp = subprocess.run(["g++", "-std=c++17", "-g", "-O0", args.source, "-o", binary],
                        capture_output=True, text=True)
    if cp.returncode != 0:
        with open(args.out, "w") as f:
            json.dump({"version": "smoke-1", "status": "compile_error",
                       "message": cp.stderr[-4000:]}, f)
        return 0

    env = dict(os.environ, SMOKE_OUT=args.out, SMOKE_SRC=os.path.abspath(args.source),
               SMOKE_INPUT=os.path.abspath(args.input) if args.input else "/dev/null",
               SMOKE_MAX=str(args.max_steps))
    gp = subprocess.run(["gdb", "-q", "-batch", "-nx", "-x", os.path.join(HERE, "smoke_gdb.py"),
                         binary], env=env, capture_output=True, text=True)
    if not os.path.exists(args.out):
        with open(args.out, "w") as f:
            json.dump({"version": "smoke-1", "status": "tracer_failed",
                       "message": (gp.stdout + gp.stderr)[-4000:]}, f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
