"""CLI của worker.

    python3 -m cpviz_sandbox trace main.cpp [--input in.txt] [--engine DIR --entry trace_cpp.py]
    python3 -m cpviz_sandbox check          # tự kiểm tra: trace một bài mẫu nhỏ
    python3 -m cpviz_sandbox cleanup        # dọn cgroup/thư mục job sót lại sau sự cố
    python3 -m cpviz_sandbox agent          # nhận việc từ API qua HTTPS (bước 4, xem agent.py)

Biến môi trường (đặt sẵn trong worker/Dockerfile):
    CPVIZ_ENGINE_DIR, CPVIZ_ENGINE_ENTRY  engine dùng mặc định
    CPVIZ_BOOTSTRAP_CGROUP=1              dựng cgroup v2 khi khởi động (trong container)
    CPVIZ_REQUIRE_CGROUP=1                từ chối chạy nếu không giới hạn được RAM/tiến trình
    CPVIZ_API_URL, CPVIZ_WORKER_TOKEN     cho lệnh agent (xem agent.py)
"""
import argparse
import json
import os
import sys

from .jail import bootstrap_cgroup_v2, cleanup_stale
from .job import DEFAULT_ENGINE, DEFAULT_ENTRY, run_trace_job

SAMPLE = """#include <bits/stdc++.h>
using namespace std;
int main() {
    int n; cin >> n;
    long long s = 0;
    for (int i = 0; i < n; i++) {
        int x; cin >> x;
        s += x;
    }
    cout << s << endl;
}
"""


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cpviz_sandbox")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trace", help="trace một file C++ trong sandbox")
    t.add_argument("source")
    t.add_argument("--input")
    t.add_argument("--engine", default=DEFAULT_ENGINE)
    t.add_argument("--entry", default=DEFAULT_ENTRY)
    sub.add_parser("check", help="tự kiểm tra sandbox + gdb")
    sub.add_parser("cleanup", help="dọn cgroup/thư mục job sót lại khi worker bị giết giữa chừng")
    sub.add_parser("agent", help="nhận việc từ API qua HTTPS, chạy trong sandbox, gửi kết quả về")
    args = ap.parse_args(argv)

    if os.environ.get("CPVIZ_BOOTSTRAP_CGROUP") == "1":
        bootstrap_cgroup_v2()
    require_cgroup = os.environ.get("CPVIZ_REQUIRE_CGROUP") == "1"

    if args.cmd == "agent":
        from .agent import main as agent_main
        return agent_main()

    if args.cmd == "cleanup":
        print(json.dumps(cleanup_stale()))
        return 0

    if args.cmd == "check":
        r = run_trace_job(SAMPLE, "3\n1 2 3\n", require_cgroup=require_cgroup)
        ok = r["status"] == "ok" and r["program_stdout"] == "6\n"
        print(json.dumps({"ok": ok, "sandbox": r["sandbox"],
                          "steps": len((r["trace"] or {}).get("steps", []))}, ensure_ascii=False))
        return 0 if ok else 1

    with open(args.source, encoding="utf-8") as f:
        code = f.read()
    stdin = ""
    if args.input:
        with open(args.input, encoding="utf-8") as f:
            stdin = f.read()
    r = run_trace_job(code, stdin, engine_dir=args.engine, entry=args.entry,
                      require_cgroup=require_cgroup)
    json.dump(r, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0 if r["status"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
