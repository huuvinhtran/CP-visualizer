#!/usr/bin/env python3
"""
Test hồi quy cho bộ nhận diện kỹ thuật và tracer.

    python3 tests/test_cpviz.py            # chỉ test nhận diện (nhanh, không cần gdb)
    python3 tests/test_cpviz.py --trace    # thêm test tracer (cần g++ + gdb)

Mỗi khi sửa luật trong engine/cpviz_engine/detect_techniques.py, chạy lại để chắc không làm hỏng
các bài đã nhận diện đúng. Thêm bài mới: bỏ file .cpp vào samples/ và thêm
một dòng vào EXPECTED.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
from cpviz_engine.detect_techniques import detect  # noqa: E402

# file -> (kỹ thuật chính bắt buộc phải có, kỹ thuật không được xuất hiện)
EXPECTED = {
    "segment_tree.cpp": ({"segment_tree"}, {"binary_search", "dsu"}),
    "dijkstra.cpp": ({"dijkstra"}, {"bfs"}),
    "dsu_fenwick.cpp": ({"dsu", "fenwick"}, {"segment_tree"}),
    "lis_binary_search.cpp": ({"lis"}, set()),
    "knapsack.cpp": ({"knapsack"}, set()),
    "kmp.cpp": ({"kmp"}, set()),
    "grid_bfs.cpp": ({"bfs", "grid_traversal"}, {"dijkstra"}),
    "lca.cpp": ({"binary_lifting"}, set()),
    "sieve_pow.cpp": ({"sieve", "binpow", "mod_inverse"}, set()),
    "kruskal.cpp": ({"kruskal", "dsu"}, set()),
    "binsearch_answer.cpp": ({"binary_search_answer"}, set()),
    "sparse_table.cpp": ({"sparse_table"}, set()),
    "lcs.cpp": ({"lcs_edit"}, {"sparse_table"}),
    "two_pointers.cpp": ({"two_pointers"}, set()),
    "trie.cpp": ({"trie"}, set()),
    "matrix_expo.cpp": ({"matrix_expo"}, set()),
    "convex_hull.cpp": ({"convex_hull"}, set()),
    "digit_dp.cpp": ({"digit_dp"}, set()),
    "prim.cpp": ({"prim"}, {"dijkstra"}),
    "fibonacci_memo.cpp": ({"memoization"}, set()),
    "zero_one_bfs.cpp": ({"zero_one_bfs"}, {"dijkstra"}),
    "deque_palindrome.cpp": (set(), {"zero_one_bfs"}),
}

EXPECTED_COMPLEXITY = {
    "dijkstra.cpp": "O((n + m) log n)",
    "kmp.cpp": "O(n + m)",
    "knapsack.cpp": "O(n · W)",
}


def test_detection():
    fails = 0
    for fname, (must, must_not) in EXPECTED.items():
        code = open(os.path.join(ROOT, "samples", fname)).read()
        res = detect(code)
        primary = {t["id"] for t in res["techniques"] if t["primary"]}
        allfound = {t["id"] for t in res["techniques"]}
        missing = must - primary
        wrong = must_not & allfound
        exp_c = EXPECTED_COMPLEXITY.get(fname)
        bad_c = exp_c and res["complexity"]["estimate"] != exp_c
        ok = not missing and not wrong and not bad_c
        fails += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {fname:<24} chính={sorted(primary)}"
              + (f" thiếu={sorted(missing)}" if missing else "")
              + (f" thừa={sorted(wrong)}" if wrong else "")
              + (f" độ phức tạp={res['complexity']['estimate']!r} (mong đợi {exp_c!r})" if bad_c else ""))
    return fails


def test_trace():
    from cpviz_engine.trace_cpp import trace_file as trace
    cases = [
        ("segment_tree.cpp", "segment_tree.in", "6\n14\n", lambda t: t["steps"][-1]["globals"]["tree"]["value"][1] == 14),
        ("dijkstra.cpp", "dijkstra.in", "0 3 1 4 \n", None),
        ("dsu_fenwick.cpp", None, "1 15\n", None),
        ("lis_binary_search.cpp", "lis_binary_search.in", "4\n", None),
    ]
    fails = 0
    for src, inp, expected_out, extra in cases:
        text = open(os.path.join(ROOT, "samples", inp)).read() if inp else ""
        t = trace(os.path.join(ROOT, "samples", src), text)
        ok = t["status"] == "finished" and t["stdout"] == expected_out and (extra is None or extra(t))
        fails += not ok
        print(f"{'OK  ' if ok else 'FAIL'} trace {src:<22} status={t['status']} bước={len(t['steps'])} stdout={t['stdout']!r}")
    return fails


if __name__ == "__main__":
    f = test_detection()
    if "--trace" in sys.argv:
        f += test_trace()
    print("\nTất cả đều qua." if f == 0 else f"\n{f} test lỗi.")
    sys.exit(1 if f else 0)
