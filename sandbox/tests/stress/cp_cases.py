"""Kiểm tra sandbox (bước 3) với code kiểu thi thật, qua đúng đường run_trace_job.

Chạy (từ gốc repo): sudo python3 sandbox/tests/stress/cp_cases.py [thư mục sandbox] [lọc,tên]
Mỗi ca so output trong sandbox với output khi biên dịch và chạy thẳng (code tin cậy của mình).
"""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SANDBOX = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, SANDBOX)
from cpviz_sandbox.job import run_trace_job, MAX_CODE_BYTES, MAX_STDIN_BYTES  # noqa: E402

HDR = "#include <bits/stdc++.h>\nusing namespace std;\n"


def native(code, stdin, flags=("-std=gnu++17", "-O0")):
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "a.cpp")
        open(src, "w").write(code)
        r = subprocess.run(["g++", *flags, src, "-o", os.path.join(d, "a")], capture_output=True)
        if r.returncode:
            return None
        try:
            p = subprocess.run([os.path.join(d, "a")], input=stdin.encode(), capture_output=True,
                               cwd=d, timeout=20)
        except subprocess.TimeoutExpired:
            return None
        return p.stdout.decode(errors="replace")


CASES = []


def case(name, code, stdin="", expect_status="ok", trace_status="finished", check=None,
         compare_native=True):
    CASES.append(dict(name=name, code=code, stdin=stdin, expect_status=expect_status,
                      trace_status=trace_status, check=check, compare_native=compare_native))


def samples(root):
    for name in ("segment_tree", "dijkstra", "dsu_fenwick", "lis_binary_search", "kmp",
                 "knapsack", "kruskal", "grid_bfs", "lca", "sieve_pow", "binsearch_answer"):
        src = os.path.join(root, "samples", name + ".cpp")
        inp = os.path.join(root, "samples", name + ".in")
        case("mẫu " + name, open(src).read(), open(inp).read() if os.path.exists(inp) else "",
             trace_status=None)


# ---- Code kiểu thi -----------------------------------------------------------------
case("freopen BAI.INP/BAI.OUT", HDR + """
int main(){
    freopen("BAI.INP","r",stdin);
    freopen("BAI.OUT","w",stdout);
    int n; cin >> n; long long s = 0;
    for (int i = 0; i < n; i++) { int x; cin >> x; s += x; }
    cout << s << "\\n";
}""", "3\n1 2 3\n", check=lambda r: r["program_stdout"] == "6\n", compare_native=False)

case("#define int long long + signed main", HDR + """
#define int long long
signed main(){
    ios::sync_with_stdio(false); cin.tie(nullptr);
    int a, b; cin >> a >> b;
    int c = a * b;
    cout << c << "\\n";
}""", "1000000000 1000000000\n")

case("#pragma GCC optimize/target", "#pragma GCC optimize(\"O3,unroll-loops\")\n"
     "#pragma GCC target(\"avx2,bmi,bmi2,popcnt\")\n" + HDR + """
int main(){ int n; cin >> n; int s = 0; for (int i = 1; i <= n; i++) s += i; cout << s; }""",
     "10\n")


def big_ll_check(r):
    # 10^18 phải được ghi dạng chuỗi (JS làm tròn số > 2^53)
    for st in r["trace"]["steps"]:
        for fr in st["stack"]:
            v = fr["locals"].get("x")
            if v and v.get("value") not in (None,) and str(v["value"]) == "1000000000000000000":
                return isinstance(v["value"], str)
    return False


case("long long 10^18 ghi dạng chuỗi", HDR + """
int main(){
    long long x = 1000000000000000000LL;
    x += 1;
    cout << x;
}""",
     check=big_ll_check)

case("mảng toàn cục 10^6", HDR + """
int a[1000005]; long long pre[1000005];
int main(){ int n; cin >> n; for (int i = 1; i <= n; i++) { cin >> a[i]; pre[i] = pre[i-1] + a[i]; }
 cout << pre[n]; }""", "5\n1 2 3 4 5\n")

case("đọc tới hết input (while cin)", HDR + """
int main(){ long long x, s = 0; while (cin >> x) s += x; cout << s << endl; }""",
     "1 2 3\n4 5\n")

case("scanf/printf", "#include <cstdio>\nint main(){ int n; scanf(\"%d\", &n);"
     " long long s=0; for(int i=0;i<n;i++){int x; scanf(\"%d\",&x); s+=x;} printf(\"%lld\\n\", s); }",
     "4\n10 20 30 40\n")

case("STL: map/set/pair/vector 2D", HDR + """
int main(){
    map<string,int> cnt; set<int> st; vector<vector<int>> g(3, vector<int>(3, 0));
    pair<int,int> p = {1, 2};
    string w; while (cin >> w) cnt[w]++;
    for (int i = 0; i < 3; i++) { st.insert(i * 2); g[i][i] = i; }
    cout << cnt["a"] << ' ' << st.size() << ' ' << g[2][2] << ' ' << p.second << "\\n";
}""", "a b a c\n")

case("đệ quy + lambda", HDR + """
int fib(int n){ return n < 2 ? n : fib(n-1) + fib(n-2); }
int main(){ auto sq = [](int x){ return x * x; }; cout << fib(10) << ' ' << sq(7) << "\\n"; }""",
     trace_status=None)

case("comment tiếng Việt + chuỗi Unicode", HDR + """
// Bài toán: tính tổng các số (đề thi HSG tỉnh)
int main(){
    string s = "Xin chào thế giới"; // chuỗi có dấu
    int n; cin >> n;
    cout << s << ' ' << n * 2 << "\\n";
}""", "21\n")

CRLF_LF = HDR + """
int main(){
    int a, b;
    cin >> a >> b;
    cout << a + b << "\\n";
}"""


def same_as_lf(r):
    lf = run_trace_job(CRLF_LF, "2 3\n")
    return ([s["line"] for s in r["trace"]["steps"]] == [s["line"] for s in lf["trace"]["steps"]]
            and r["trace"]["code"] == CRLF_LF and r["program_stdout"] == lf["program_stdout"])


case("xuống dòng CRLF (Windows)", CRLF_LF.replace("\n", "\r\n"), "2 3\r\n", check=same_as_lf)

case("không có xuống dòng cuối file", HDR + "int main(){ cout << 42; }")

case("input rỗng", HDR + "int main(){ int n = -1; cin >> n; cout << n; }", "")

case("__int128 + builtin", HDR + """
int main(){ __int128 x = (__int128)1e18 * 100; long long hi = (long long)(x / 1000000000000LL);
 cout << hi << ' ' << __builtin_popcount(255) << ' ' << __gcd(12, 18) << "\\n"; }""")

case("tab + dòng rất dài", HDR + "int main(){\n\tint s = 0;\n\t" +
     "s += 1; " * 400 + "\n\tcout << s;\n}")

case("stdout > 64 KiB bị cắt", HDR + """
int main(){ for (int i = 0; i < 30000; i++) cout << i << '\\n'; }""",
     trace_status=None, compare_native=False,
     check=lambda r: len(r["program_stdout"]) <= 64 * 1024 + 16)

case("ifstream BAI.INP (hạn chế đã biết)", HDR + """
int main(){ ifstream fin("BAI.INP"); int n = 0; fin >> n; cout << n * 2; }""", "21\n",
     compare_native=False, check=lambda r: True)

# ---- Lỗi do người dùng -------------------------------------------------------------
case("lỗi dịch", HDR + "int main(){ int x = ; cout << y; }", expect_status="ok",
     trace_status="compile_error", compare_native=False,
     check=lambda r: "main.cpp" in (r["trace"]["error"] or "") or ":2:" in (r["trace"]["error"] or ""))

case("chia cho 0 (SIGFPE)", HDR + "int main(){ int a = 1, b = 0; cin >> b; cout << a / b; }", "0\n",
     trace_status="runtime_error", compare_native=False)

case("truy cập ngoài mảng (SIGSEGV)", HDR + """
int main(){ int *p = nullptr; int n; cin >> n; p[n] = 5; cout << "x"; }""", "0\n",
     trace_status="runtime_error", compare_native=False)

case("assert sai (SIGABRT)", HDR + "int main(){ int n = 3; assert(n == 4); }",
     trace_status="runtime_error", compare_native=False)

case("return 1 từ main", HDR + "int main(){ cout << 1; return 1; }", trace_status=None,
     compare_native=False)

case("vòng lặp vô hạn -> trace một phần", HDR + """
int main(){ long long i = 0; while (true) { i++; } }""", trace_status=None, compare_native=False,
     check=lambda r: r["trace"]["status"] in ("timeout", "step_limit") and len(r["trace"]["steps"]) > 0)

case("quá 3.000 bước", HDR + """
int main(){ int s = 0;
for (int i = 0; i < 100000; i++)
    s += i % 7;
cout << s; }""", trace_status="step_limit", compare_native=False)

case("đệ quy sâu 10^5 tầng", HDR + """
int d(int n){ return n == 0 ? 0 : 1 + d(n - 1); }
int main(){ cout << d(100000); }""", trace_status=None)

case("chuỗi 10^6 ký tự (giá trị bị cắt 200 ký tự)", HDR + """
int main(){ string s(1000000, 'x'); s[5] = 'y'; cout << s.size(); }""",
     check=lambda r: all(len(json.dumps(v)) < 2000 for st in r["trace"]["steps"]
                         for fr in st["stack"] for v in fr["locals"].values()))


def limit_cases():
    out = []
    code_ok = HDR + "int main(){ cout << 1; }\n"
    code_max = code_ok + "/" * (MAX_CODE_BYTES - len(code_ok.encode()))
    out.append(("code đúng 64 KiB", code_max, "", lambda r: r["status"] == "ok"))
    out.append(("code 64 KiB + 1 byte", code_max + "/", "", lambda r: r["status"] == "rejected"))
    out.append(("input đúng 64 KiB", code_ok, "1" * MAX_STDIN_BYTES, lambda r: r["status"] == "ok"))
    out.append(("input 64 KiB + 1", code_ok, "1" * (MAX_STDIN_BYTES + 1),
                lambda r: r["status"] == "rejected"))
    out.append(("code chứa chữ có dấu tính theo byte", HDR + "// " + "ệ" * (MAX_CODE_BYTES // 3),
                "", lambda r: r["status"] == "rejected"))
    return out


def main():
    root = os.path.dirname(os.path.abspath(SANDBOX))
    samples(root)
    results, fails = [], 0
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    for c in CASES:
        if only and not any(o in c["name"] for o in only):
            continue
        t0 = time.time()
        r = run_trace_job(c["code"], c["stdin"])
        dt = time.time() - t0
        problems = []
        if r["status"] != c["expect_status"]:
            problems.append(f"status={r['status']} (mong {c['expect_status']}) {r.get('trace_error')}"
                            f" {r['engine_stderr'][-300:]}")
        tr = r.get("trace")
        if tr is not None:
            if c["trace_status"] and tr["status"] != c["trace_status"]:
                problems.append(f"trace.status={tr['status']} (mong {c['trace_status']}) err={tr.get('error')!r:.200}")
            if tr.get("stdout") is not None and r["program_stdout"] and tr["stdout"] != r["program_stdout"][:len(tr["stdout"])]:
                problems.append("trace.stdout khác program_stdout")
            if c["compare_native"] and c["expect_status"] == "ok":
                exp = native(c["code"], c["stdin"])
                if exp is not None and r["program_stdout"] != exp:
                    problems.append(f"stdout {r['program_stdout']!r:.80} != chạy thẳng {exp!r:.80}")
        if c["check"] and not problems:
            try:
                if not c["check"](r):
                    problems.append("check riêng không qua")
            except Exception as e:  # noqa: BLE001
                problems.append(f"check lỗi: {type(e).__name__}: {e}")
        ok = not problems
        fails += not ok
        steps = len(tr["steps"]) if tr else None
        info = f"{r['status']}/{tr['status'] if tr else '-'} bước={steps} {dt:.1f}s RAM={r['sandbox'].get('mem_peak_mb') if 'sandbox' in r else '-'}MB"
        print(("OK   " if ok else "FAIL ") + f"{c['name']:<42} {info}" + ("" if ok else "\n     " + "\n     ".join(problems)))
        results.append(dict(name=c["name"], ok=ok, status=r["status"],
                            trace_status=tr["status"] if tr else None, steps=steps, secs=round(dt, 2),
                            stdout=r["program_stdout"][:200], problems=problems,
                            stopped_line=tr.get("stopped_line") if tr else None,
                            error=(tr.get("error") or "")[:300] if tr else r.get("reason")))
    for name, code, stdin, chk in (limit_cases() if not only or "giới hạn" in only else []):
        r = run_trace_job(code, stdin)
        ok = chk(r)
        fails += not ok
        print(("OK   " if ok else "FAIL ") + f"{name:<42} {r['status']} {r.get('reason', '')}")
        results.append(dict(name=name, ok=ok, status=r["status"], reason=r.get("reason")))
    out = os.path.join(tempfile.gettempdir(), "cpviz-stress-cp_cases.json")
    json.dump(results, open(out, "w"), ensure_ascii=False, indent=1)
    print("chi tiết:", out)
    print(f"\n{len(results) - fails}/{len(results)} ca qua")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
