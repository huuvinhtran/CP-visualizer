#!/usr/bin/env python3
"""
cpviz.py — Một lệnh: code C++ + input -> trace + nhận diện kỹ thuật + trang HTML.

    python3 cpviz.py solution.cpp --input in.txt --html viewer.html [--json result.json]

Các bước:
  1. trace_cpp.trace()        : chạy thật dưới gdb, ghi từng bước (nguồn sự thật)
  2. detect_techniques.detect(): nhận diện kỹ thuật + độ phức tạp (heuristic tĩnh)
  3. build_viewer.build()     : ghép thành HTML tự chứa (xem offline được)
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from trace_cpp import trace  # noqa: E402
from detect_techniques import detect  # noqa: E402
from build_viewer import build  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--input", help="file stdin")
    ap.add_argument("--html", default="viewer.html")
    ap.add_argument("--json", help="lưu thêm kết quả trace + detection dạng JSON")
    ap.add_argument("--max-steps", type=int, default=3000)
    ap.add_argument("--max-elems", type=int, default=64)
    args = ap.parse_args()

    input_text = open(args.input).read() if args.input else ""
    t = trace(args.source, input_text, args.max_steps, args.max_elems)
    d = detect(t.get("code", open(args.source).read()))
    with open(args.html, "w") as f:
        f.write(build(t, d))
    if args.json:
        with open(args.json, "w") as f:
            json.dump({"trace": t, "detection": d}, f, ensure_ascii=False)
    prim = [f"{x['name']} [{x['level']}]" for x in d["techniques"] if x["primary"]]
    print(f"status: {t['status']}  ·  {len(t['steps'])} bước")
    print(f"kỹ thuật: {', '.join(prim) or '(không rõ)'}")
    print(f"độ phức tạp: {d['complexity']['estimate']}")
    print(f"viewer: {args.html}")
    if t.get("error"):
        print("lỗi:", t["error"][:500], file=sys.stderr)


if __name__ == "__main__":
    main()
