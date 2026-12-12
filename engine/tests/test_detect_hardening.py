"""detect() trên code đối nghịch: phải nhanh, không ném ngoại lệ, giữ đúng số dòng.

detect() là phân tích tĩnh nên API chạy nó trên máy API (không trong sandbox) với code người
dùng tới 64 KiB. Trước bản sửa: 64 KiB dấu cách mất ~64 s, 64 KiB chữ `a` không xong sau
nhiều phút (regex O(n²)), `#define NL "\\q"` làm detect() ném PatternError, và
`#define endl '\\n'` chèn xuống dòng thật làm lệch số dòng bằng chứng.

    python3 -m pytest engine/tests/test_detect_hardening.py -v     (không cần g++/gdb)
"""
import os
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE)))

from cpviz_engine import detect  # noqa: E402
from cpviz_engine.detect_techniques import COMPILED, expand_macros, recursive_functions  # noqa: E402

L = 64 * 1024


def _rep(s):
    return (s * (L // len(s) + 1))[:L]


ADVERSARIAL = {
    "spaces": " " * L,
    "identifier": "a" * L,
    "identifiers_48": _rep("a" * 48 + " "),
    "dp_assign_chain": _rep("dp[i][j] = dp[i-1][j] + "),
    "while_unclosed": _rep("while("),
    "function_unclosed": _rep("int f(int x){"),
    "macro_bomb": ("#define A A A A A A A A A A A A A A A A\n" + _rep("A "))[:L],
    "fn_macro_bomb": ("#define F(x) F(x) F(x) F(x)\n" + _rep("F(1) "))[:L],
    "define_unclosed": _rep("#define f(\n"),
}

# Trên máy dựng (2 vCPU) mỗi ca dưới 0,7 s; ngưỡng rộng cho runner CI chậm.
MAX_SECONDS = 5.0


@pytest.mark.parametrize("name", sorted(ADVERSARIAL))
def test_adversarial_input_is_fast(name):
    t0 = time.perf_counter()
    res = detect(ADVERSARIAL[name])
    elapsed = time.perf_counter() - t0
    assert isinstance(res["techniques"], list)
    assert elapsed < MAX_SECONDS, f"{name}: {elapsed:.2f}s"


def test_macro_body_with_backslash_does_not_crash():
    code = '#define NL "\\q"\n#define P(x) cout << x\nint main() { P("\\d"); cout << NL; }\n'
    detect(code)  # trước đây: re.PatternError: bad escape \q


def test_endl_macro_keeps_line_numbers():
    code = ("#include <bits/stdc++.h>\n"
            "#define endl '\\n'\n"
            "using namespace std;\n"
            "int p[100];\n"
            "int main() {\n"
            "    cout << 1 << endl;\n"
            "    cout << 2 << endl;\n"
            "    for (int i = 0; i < 10; i++) p[i] = i;\n"
            "}\n"
            "int find(int x) { return p[x] == x ? x : p[x] = find(p[x]); }\n")
    assert expand_macros(code).count("\n") == code.count("\n")
    dsu = [t for t in detect(code)["techniques"] if t["id"] == "dsu"]
    assert dsu and [e["line"] for e in dsu[0]["evidence"]] == [10]


def test_multiline_function_macro_call_keeps_line_numbers():
    code = "#define F(a, b) ((a) + (b))\nint x = F(1,\n          2);\nint y;\n"
    assert expand_macros(code).count("\n") == code.count("\n")


def test_recursive_functions_shapes():
    code = """
template <class T, int N = 4>
T power(T a, int b) { return b == 0 ? 1 : a * power(a, b - 1); }
long long
solve(int n) {
    if (n <= 1) return 1;
    return solve(n - 1) + solve(n - 2);
}
struct DSU {
    int p[100];
    int find(int x) const { return p[x] == x ? x : find(p[x]); }
};
int helper(int x) { return x + 1; }
int main() { int v = helper(3); return v; }
"""
    assert recursive_functions(code) == ["find", "power", "solve"]


def test_no_match_inside_identifier():
    # `(\\w+)\\s*=\\s*\\1\\s*\\*\\s*\\1` (bình phương trong luỹ thừa nhị phân) từng khớp "a = a * a"
    # ngay giữa "xa = a * a"; giờ chỉ khớp từ đầu một định danh.
    sq = [rx for rid, *_rest in COMPILED if rid == "binpow" for rx, _w in _rest[4]
          if r"\1\s*\*\s*\1" in rx.pattern]
    assert sq
    assert not sq[0].search("xa = a * a % m;")
    assert sq[0].search("a = a * a % m;")
