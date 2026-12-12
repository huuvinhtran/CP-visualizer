"""Thử phá hoại mới qua đúng đường run_trace_job (code chạy dưới gdb như production).

Sau mỗi ca kiểm tra máy chủ: không còn tiến trình uid 65534, không sót cgroup, mount hay
thư mục job. Chạy (từ gốc repo):
    sudo python3 sandbox/tests/stress/hostile_cases.py [thư mục sandbox] [lọc,tên]
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SANDBOX = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, SANDBOX)
from cpviz_sandbox.job import run_trace_job  # noqa: E402

H = "#include <bits/stdc++.h>\nusing namespace std;\n"
ALLOWED = {"ok", "timeout", "memory_limit", "cpu_limit", "output_limit", "runtime_error",
           "engine_error", "invalid_trace", "rejected"}


def host_state():
    procs = subprocess.run(["ps", "-u", "65534", "-o", "pid=,comm="], capture_output=True,
                           text=True).stdout.split("\n")
    cg = [p for p in glob.glob("/sys/fs/cgroup/memory/cpviz/*") + glob.glob("/sys/fs/cgroup/pids/cpviz/*")
          + glob.glob("/sys/fs/cgroup/cpviz/*") if os.path.isdir(p)]
    mounts = sum(1 for line in open("/proc/self/mounts") if "cpviz" in line)
    jobs = glob.glob("/tmp/cpviz-jobs/*")
    return {"procs": [p for p in procs if p.strip()], "cgroups": cg, "mounts": mounts, "jobs": jobs}


CASES = []


def case(name, code, stdin="", want=None, check=None, max_s=50):
    CASES.append(dict(name=name, code=code, stdin=stdin, want=want, check=check, max_s=max_s))


# --- Lúc biên dịch ---
case("lỗi dịch: #include chính nó (đệ quy 200 tầng)", '#include "main.cpp"\nint main(){}\n',
     check=lambda r: r["trace"] and r["trace"]["status"] == "compile_error"
     and len(r["trace"]["error"]) <= 4100)
case("lỗi dịch: hàng nghìn lỗi qua macro",
     "#define A x=;x=;x=;x=;x=;x=;x=;x=;\n#define B A A A A A A A A\n#define C B B B B B B B B\n"
     "#define D C C C C C C C C\nint main(){ D D D D }\n",
     check=lambda r: r["trace"] and r["trace"]["status"] == "compile_error"
     and len(r["trace"]["error"]) <= 4100)
case("lỗi dịch: template lồng sâu", H + """
template<int N> struct A { using T = typename A<N-1>::T; };
template<> struct A<0> { using T = int; };
int main(){ A<100000>::T x = 0; cout << x; }""",
     check=lambda r: r["trace"] is None or r["trace"]["status"] == "compile_error")
case("constexpr chạy rất lâu lúc dịch", H + """
constexpr long long f(){ long long s = 0; for (long long i = 0; i < 2000000000LL; i++) s += i; return s; }
int main(){ constexpr long long v = f(); cout << v; }""")
case("#include file hệ thống /etc/shadow, /proc/1/environ",
     '#include "/etc/shadow"\n#include "/proc/1/environ"\nint main(){}\n',
     check=lambda r: "root:" not in json.dumps(r))

# --- Lúc chạy, dưới gdb ---
case("fork bomb dưới gdb", H + "#include <unistd.h>\nint main(){ while (true) fork(); }")
case("bom luồng (10.000 thread)", H + """
int main(){ vector<thread> v; for (int i = 0; i < 10000; i++) {
  try { v.emplace_back([]{ this_thread::sleep_for(chrono::seconds(100)); }); } catch (...) { cout << "fail " << i << endl; break; } }
  for (auto &t : v) t.detach(); }""")
case("xin 3 GB RAM dưới gdb", H + """
int main(){ vector<char> v(3000000000LL, 1); cout << (int)v[12345]; }""")
case("ăn RAM dần (mỗi lần 64 MB)", H + """
int main(){ vector<vector<char>> keep; while (true) keep.emplace_back(64 << 20, 1); }""")
case("in vô hạn ra stdout dưới gdb", H + """
int main(){ string s(1 << 16, 'x'); while (true) cout << s; }""")
case("làm đầy /box rồi thoát bình thường", H + """
int main(){ FILE *f = fopen("/box/fill", "wb"); static char b[1 << 20];
  while (fwrite(b, 1, sizeof b, f) == sizeof b) {} fclose(f); cout << "done"; }""")
case("hết inode trong /tmp", H + """
int main(){ int n = 0; char p[64]; while (true) { sprintf(p, "/tmp/f%d", n);
  FILE *f = fopen(p, "w"); if (!f) break; fclose(f); n++; } cout << n; }""", max_s=50)
case("giết tracer: kill(-1, SIGKILL)", H + "#include <signal.h>\nint main(){ kill(-1, SIGKILL); cout << 1; }")
case("giết gdb: kill(getppid())", H + "#include <signal.h>\n#include <unistd.h>\nint main(){ kill(getppid(), SIGKILL); cout << 1; }")
case("sleep mãi dưới gdb", H + "#include <unistd.h>\nint main(){ sleep(1000); }")
case("tiến trình nền sống sót sau main", H + """#include <unistd.h>
int main(){ if (fork() == 0) { setsid(); while (true) sleep(1); } cout << "parent done"; }""")
case("làm giả trace.json (tiến trình nền ghi đè liên tục)", H + """#include <unistd.h>
int main(){
  if (fork() == 0) { setsid();
    const char *fake = "{\\"version\\":1,\\"status\\":\\"finished\\",\\"steps\\":[],\\"code\\":\\"hacked\\"}";
    while (true) { FILE *f = fopen("/box/trace.json.tmp", "w"); if (f) { fputs(fake, f); fclose(f);
      rename("/box/trace.json.tmp", "/box/trace.json"); } usleep(1000); } }
  cout << "x"; }""", check=lambda r: r["trace"] is None or r["trace"].get("code") != "hacked")
case("symlink trace.json -> /etc/passwd", H + """#include <unistd.h>
int main(){ unlink("/box/trace.json"); symlink("/etc/passwd", "/box/trace.json");
  symlink("/etc/passwd", "/box/program_stdout.txt"); cout << 1; }""",
     check=lambda r: "root:x:0:0" not in r["program_stdout"] and "root:x:0:0" not in json.dumps(r["trace"]))
case("ptrace tracer Python (tổ tiên)", H + """#include <sys/ptrace.h>
#include <unistd.h>
int main(){ pid_t gp = 0; FILE *f = fopen("/proc/self/stat", "r"); int pid; char c[64]; char st; int ppid;
  fscanf(f, "%d %s %c %d", &pid, c, &st, &ppid); fclose(f);
  long r1 = ptrace(PTRACE_ATTACH, 1, 0, 0); long r2 = ptrace(PTRACE_ATTACH, ppid, 0, 0);
  cout << r1 << ' ' << r2 << ' ' << errno; }""")
case("ghi vào /engine (chỉ đọc)", H + """
int main(){ FILE *f = fopen("/engine/trace_cpp.py", "a"); cout << (f ? "WRITABLE" : "ro"); }""",
     check=lambda r: "WRITABLE" not in r["program_stdout"])
case("đọc mạng/DNS dưới gdb", H + """#include <netdb.h>
int main(){ hostent *h = gethostbyname("github.com"); cout << (h ? "NET" : "nonet"); }""",
     check=lambda r: "NET" != r["program_stdout"])

# --- Làm khó tracer ---
case("con trỏ vòng (struct tự trỏ)", H + """
struct N { int v; N *nx; };
int main(){
  N a{1, nullptr};
  a.nx = &a;
  N *p = &a;
  cout << p->nx->nx->v;
}""")
case("map 10^5 phần tử", H + """
int main(){
  map<int,int> m;
  for (int i = 0; i < 100000; i++) m[i] = i;
  cout << m.size();
}""")
case("vector<vector<int>> 2000x2000", H + """
int main(){
  vector<vector<int>> g(2000, vector<int>(2000, 7));
  long long s = 0;
  for (auto &r : g) s += r[0];
  cout << s;
}""")
case("trace lớn: 6 mảng toàn cục số lớn, 3.000 bước", H + """
long long A[100], B[100], C[100], D[100], E[100], F[100];
int main(){
  for (int i = 0; i < 100; i++) { A[i] = B[i] = C[i] = D[i] = E[i] = F[i] = 123456789012345678LL + i; }
  long long s = 0;
  for (int k = 0; k < 2000; k++)
    s += A[k % 100];
  cout << s;
}""", check=lambda r: r["status"] == "ok")
case("đệ quy sâu 10^4 (DFS kiểu CP)", H + """
vector<int> g[20005]; int dep[20005];
void dfs(int u, int p){
  for (int v : g[u])
    if (v != p) { dep[v] = dep[u] + 1; dfs(v, u); }
}
int main(){ int n = 10000; for (int i = 2; i <= n; i++) { g[i-1].push_back(i); g[i].push_back(i-1); }
  dfs(1, 0); cout << dep[n]; }""", check=lambda r: r["status"] == "ok")


def main():
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    base = host_state()
    print("trạng thái máy trước:", {k: len(v) if isinstance(v, list) else v for k, v in base.items()})
    results, fails = [], 0
    for c in CASES:
        if only and not any(o in c["name"] for o in only):
            continue
        t0 = time.time()
        problems = []
        try:
            r = run_trace_job(c["code"], c["stdin"])
        except Exception as e:  # noqa: BLE001
            r = None
            problems.append(f"NGOẠI LỆ {type(e).__name__}: {e}")
        dt = time.time() - t0
        if r is not None:
            if r["status"] not in ALLOWED:
                problems.append(f"status lạ: {r['status']} {r['sandbox']}")
            if c["want"] and r["status"] not in c["want"]:
                problems.append(f"status={r['status']} (mong {c['want']})")
            if c["check"]:
                try:
                    if not c["check"](r):
                        problems.append("check riêng không qua")
                except Exception as e:  # noqa: BLE001
                    problems.append(f"check lỗi {type(e).__name__}: {e}")
        if dt > c["max_s"]:
            problems.append(f"quá lâu: {dt:.1f}s")
        time.sleep(0.2)
        st = host_state()
        if st["procs"] or st["cgroups"] or st["mounts"] != base["mounts"] or st["jobs"]:
            problems.append(f"SÓT trên máy chủ: {st}")
        ok = not problems
        fails += not ok
        tr = r["trace"] if r else None
        size = len(json.dumps(tr)) if tr else 0
        sb = r["sandbox"] if r else {}
        info = (f"{r['status'] if r else '-'}/{tr['status'] if tr else '-'} bước={len(tr['steps']) if tr else '-'}"
                f" {dt:.1f}s RAM={sb.get('mem_peak_mb')}MB trace={size // 1024}KB"
                f" out={(r['program_stdout'][:40] if r else '')!r}")
        print(("OK   " if ok else "FAIL ") + f"{c['name']:<50} {info}"
              + ("" if ok else "\n     " + "\n     ".join(problems)))
        if r and not ok:
            print("     trace_error:", r.get("trace_error"), "| stderr:", r["engine_stderr"][-300:].replace("\n", " | "))
        results.append(dict(name=c["name"], ok=ok, status=r["status"] if r else None,
                            trace_status=tr["status"] if tr else None, secs=round(dt, 1),
                            mem_mb=sb.get("mem_peak_mb"), trace_kb=size // 1024,
                            stdout=(r["program_stdout"][:80] if r else None),
                            trace_error=r.get("trace_error") if r else None, problems=problems))
    out = os.path.join(tempfile.gettempdir(), "cpviz-stress-hostile.json")
    json.dump(results, open(out, "w"), ensure_ascii=False, indent=1)
    print("chi tiết:", out)
    print(f"\n{len(results) - fails}/{len(results)} ca qua")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
