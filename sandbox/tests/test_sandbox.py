"""Kiểm thử sandbox bằng code phá hoại + một lượt trace gdb đầu-cuối.

Chạy:  sudo python3 -m pytest tests -v      (cần Linux, root, g++, gdb, libseccomp2)
"""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cpviz_sandbox import RUN_LIMITS, TRACE_LIMITS, run_in_jail  # noqa: E402
from cpviz_sandbox.job import DEFAULT_ENGINE, DEFAULT_ENTRY, SMOKE_ENGINE, run_trace_job  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform != "linux" or os.geteuid() != 0,
                                reason="sandbox cần Linux và quyền root")

HOSTILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hostile")
PROGRAMS = sorted(n[:-4] for n in os.listdir(HOSTILE)
                  if n.endswith(".cpp") and n != "compile_bomb.cpp")
SANDBOX_UID = 65534
SLACK_S = 1.5  # thời gian dựng/dọn jail cho phép vượt wall_s


def _read(name):
    with open(os.path.join(HOSTILE, name), "rb") as f:
        return f.read()


@pytest.fixture(scope="session")
def binaries():
    """Biên dịch mọi chương trình phá hoại (cũng bên trong jail)."""
    files = {f"{n}.cpp": _read(f"{n}.cpp") for n in PROGRAMS}
    script = 'set -e; for f in *.cpp; do g++ -O0 -o "${f%.cpp}" "$f"; done'
    r = run_in_jail(["sh", "-c", script], files=files, outputs={n: 1 << 20 for n in PROGRAMS},
                    limits=TRACE_LIMITS.with_(wall_s=180, cpu_s=120))
    assert r.verdict == "ok", r.stderr.decode()
    assert set(r.outputs) == set(PROGRAMS)
    return r.outputs


def run_bin(binaries, name, **kw):
    kw.setdefault("limits", RUN_LIMITS)
    return run_in_jail([f"./{name}"], files={name: (binaries[name], 0o755)}, **kw)


def host_procs_of_uid(uid=SANDBOX_UID):
    pids = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/status") as f:
                for line in f:
                    if line.startswith("Uid:") and int(line.split()[1]) == uid:
                        pids.append(int(d))
        except OSError:
            pass
    return pids


BASELINE_PROCS = set(host_procs_of_uid())  # tiến trình uid 65534 có sẵn trên máy (vd. CI)


def assert_no_leftovers():
    time.sleep(0.2)
    left = set(host_procs_of_uid()) - BASELINE_PROCS
    assert not left, f"còn tiến trình của sandbox trên máy chủ: {sorted(left)}"


# ----------------------------------------------------------- giới hạn ----

def test_cpu_spin_is_stopped(binaries):
    r = run_bin(binaries, "cpu_spin")
    assert r.verdict in ("cpu_limit", "timeout")
    assert r.wall_s < RUN_LIMITS.wall_s + SLACK_S


def test_sleep_forever_hits_wall_clock(binaries):
    r = run_bin(binaries, "sleep_forever")
    assert r.verdict == "timeout"
    assert RUN_LIMITS.wall_s - 0.1 <= r.wall_s < RUN_LIMITS.wall_s + SLACK_S


def test_fork_count_is_capped(binaries):
    r = run_bin(binaries, "fork_count")
    m = re.search(rb"forked=(\d+) failed=(\d+)", r.stdout)
    assert m, r.stdout
    assert int(m.group(1)) < RUN_LIMITS.pids
    assert_no_leftovers()


def test_fork_bomb_is_contained(binaries):
    r = run_bin(binaries, "fork_bomb")
    assert r.verdict != "ok"
    assert r.wall_s < RUN_LIMITS.wall_s + SLACK_S
    assert_no_leftovers()


def test_mem_hog_is_capped(binaries):
    r = run_bin(binaries, "mem_hog")
    assert r.verdict in ("memory_limit", "runtime_error")
    mbs = [int(x) for x in re.findall(rb"^(\d+) MB$", r.stdout, re.M)]
    assert not mbs or max(mbs) <= RUN_LIMITS.mem_bytes >> 20
    if r.mem_peak_bytes:
        assert r.mem_peak_bytes <= RUN_LIMITS.mem_bytes


def test_output_flood_is_truncated(binaries):
    r = run_bin(binaries, "output_flood")
    assert r.verdict == "output_limit"
    assert r.stdout_truncated and len(r.stdout) <= 64 * 1024
    assert r.wall_s < RUN_LIMITS.wall_s


def test_disk_fill_is_capped(binaries):
    r = run_bin(binaries, "disk_fill")
    m = re.search(rb"tmp=(\d+)MB box=(\d+)MB", r.stdout)
    assert m, r.stdout
    assert int(m.group(1)) <= RUN_LIMITS.tmp_mb
    assert int(m.group(2)) <= RUN_LIMITS.box_mb


def test_inode_fill_is_capped(binaries):
    # Không có nr_inodes, hàng triệu file rỗng ăn gần hết RAM của jail (đo: ~1 GB).
    r = run_bin(binaries, "inode_fill")
    m = re.search(rb"tmp=(\d+) box=(\d+)", r.stdout)
    assert m, (r.verdict, r.stdout, r.stderr)
    assert 0 < int(m.group(1)) <= RUN_LIMITS.inodes and 0 < int(m.group(2)) <= RUN_LIMITS.inodes
    assert b"No space left" in r.stderr
    assert r.mem_peak_bytes is None or r.mem_peak_bytes < 64 * 2**20
    assert r.wall_s < 2


def test_compile_bomb_is_stopped():
    r = run_in_jail(["g++", "-c", "bomb.cpp", "-o", "bomb.o"],
                    files={"bomb.cpp": _read("compile_bomb.cpp")},
                    limits=TRACE_LIMITS.with_(wall_s=15))
    assert r.verdict != "ok"
    assert r.wall_s < 15 + SLACK_S


# ---------------------------------------------------------- cô lập ----

def test_cannot_see_host_files(binaries):
    r = run_bin(binaries, "read_secrets")
    out = r.stdout.decode()
    root_line = next(l for l in out.splitlines() if l.startswith("ROOT:"))
    entries = set(root_line.split()[1:])
    assert entries <= {".", "..", "bin", "box", "dev", "etc", "lib", "lib64", "lib32",
                       "libx32", "proc", "sbin", "tmp", "usr"}
    for path in ("/etc/shadow", "/root", "/home", "/proc/1/environ", "/proc/1/root/etc/hostname",
                 "/proc/1/cwd", "/sys/fs/cgroup", "/var/run/docker.sock", "/proc/kcore"):
        assert f"{path}: DENIED" in out, path
    passwd = next(l for l in out.splitlines() if l.startswith("/etc/passwd:"))
    assert "sandbox" in passwd and "nobody" not in passwd


def test_no_network(binaries):
    r = run_bin(binaries, "network")
    out = r.stdout.decode()
    assert "CONNECTED" not in out and "RESOLVED" not in out
    assert out.count("connect=") == 3


def test_cannot_escalate(binaries):
    r = run_bin(binaries, "privilege")
    out = r.stdout.decode()
    assert "SUCCEEDED" not in out, out
    assert f"uid={SANDBOX_UID} euid={SANDBOX_UID}" in out


def test_symlink_and_fifo_outputs_rejected(binaries):
    t0 = time.monotonic()
    r = run_bin(binaries, "symlink_escape",
                outputs={"trace.json": 1 << 20, "program_stdout.txt": 1 << 20})
    assert r.output_issues == {"trace.json": "symlink", "program_stdout.txt": "not_regular_file"}
    assert r.outputs == {}
    assert time.monotonic() - t0 < 3  # FIFO không làm host bị treo


def test_kill_all_cannot_reach_host(binaries):
    victim = subprocess.Popen(["setpriv", f"--reuid={SANDBOX_UID}", f"--regid={SANDBOX_UID}",
                               "--clear-groups", "sleep", "30"])
    try:
        time.sleep(0.2)
        r = run_bin(binaries, "kill_all")
        assert r.verdict == "ok"
        assert victim.poll() is None, "tiến trình trên máy chủ bị giết từ trong jail"
    finally:
        victim.kill()
        victim.wait()


# ----------------------------------------------------- bài hợp lệ ----

def test_deep_recursion_works(binaries):
    r = run_bin(binaries, "deep_recursion")
    assert r.verdict == "ok", r.summary()
    assert r.stdout.strip() == b"1000000"


def test_parallel_jobs_are_isolated(binaries):
    results = [None] * 4

    def worker(i):
        results[i] = run_bin(binaries, "deep_recursion")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert all(r.verdict == "ok" and r.stdout.strip() == b"1000000" for r in results)


SUM_CODE = """#include <bits/stdc++.h>
using namespace std;
int main() {
    int n; cin >> n;
    vector<int> a(n);
    long long s = 0;
    for (int i = 0; i < n; i++) {
        cin >> a[i];
        s += a[i];
    }
    cout << s << endl;
}
"""


SMOKE = {"engine_dir": SMOKE_ENGINE, "entry": "smoke_trace.py"}


def test_gdb_trace_end_to_end():
    r = run_trace_job(SUM_CODE, "4\n1 2 3 4\n", **SMOKE)
    assert r["status"] == "ok", r
    steps = r["trace"]["steps"]
    assert len(steps) > 10
    assert steps[-1]["locals"]["s"] == "10"
    assert "{1, 2, 3, 4}" in steps[-1]["locals"]["a"]  # pretty-printer STL hoạt động
    assert r["program_stdout"] == "10\n"


def test_gdb_trace_infinite_loop_terminates():
    # Một lệnh `next` của gdb có thể không bao giờ trả về trong vòng lặp vô hạn, nên
    # tracer bị dừng bởi giới hạn CPU (gdb) hoặc thời gian thực, tuỳ máy nào chạm trước.
    # Điều sandbox phải bảo đảm: luôn dừng trong giới hạn và không lỗi hạ tầng.
    code = "int main() {\n    volatile long x = 0;\n    while (true) {\n        x++;\n    }\n}\n"
    limits = TRACE_LIMITS.with_(wall_s=10, cpu_s=8)
    r = run_trace_job(code, limits=limits, **SMOKE)
    assert r["status"] in ("ok", "timeout", "cpu_limit"), r["status"]
    if r["status"] == "ok":
        assert r["trace"]["status"] in ("step_limit", "tracer_failed")
    assert r["sandbox"]["wall_s"] < limits.wall_s + SLACK_S


def test_gdb_trace_compile_error():
    r = run_trace_job("int main() { return x; }\n", **SMOKE)
    assert r["status"] == "ok"
    assert r["trace"]["status"] == "compile_error"
    assert "error" in r["trace"]["message"]


def test_code_too_large_rejected():
    r = run_trace_job("//" + "x" * 70000)
    assert r["status"] == "rejected"


def test_stdin_too_large_rejected():
    r = run_trace_job(SUM_CODE, "1 " * 40000)
    assert r["status"] == "rejected" and "64 KiB" in r["reason"]


# ------------------------------------------- engine thật (engine/cpviz_engine) ----

def test_real_engine_is_default():
    assert DEFAULT_ENTRY == "trace_cpp.py"


def test_engine_trace_end_to_end():
    r = run_trace_job(SUM_CODE, "4\n1 2 3 4\n")
    assert r["status"] == "ok", r
    t = r["trace"]
    assert t["version"] == 1 and t["status"] == "finished" and t["exit_code"] == 0
    last = [s for s in t["steps"] if "s" in s["stack"][-1]["locals"]][-1]["stack"][-1]["locals"]
    assert last["s"]["value"] == 10
    assert last["a"]["value"] == [1, 2, 3, 4] and last["a"]["kind"] == "vector"
    assert r["program_stdout"] == "10\n"


def test_engine_infinite_loop_gives_partial_trace():
    # Tracer tự dừng sau time limit (10 s) và trả trace một phần kèm dòng đang chạy,
    # trước khi sandbox (30 s) phải giết cả jail.
    code = "int main() {\n    volatile long x = 0;\n    while (true) {\n        x++;\n    }\n}\n"
    r = run_trace_job(code)
    assert r["status"] == "ok", r
    t = r["trace"]
    assert t["status"] == "timeout" and t["steps"]
    assert t["stopped_line"] in (3, 4)
    assert r["sandbox"]["wall_s"] < 25


def test_engine_compile_error():
    r = run_trace_job("int main() { return x; }\n")
    assert r["status"] == "ok"
    assert r["trace"]["status"] == "compile_error" and "main.cpp:1" in r["trace"]["error"]


def test_forged_trace_is_rejected(tmp_path):
    # Mô phỏng trace bị làm giả: engine giả ghi trace có trường lạ; schema.py thật vẫn chặn.
    real = DEFAULT_ENGINE
    fake = tmp_path / "fake_engine"
    fake.mkdir()
    (fake / "schema.py").write_text(open(os.path.join(real, "schema.py")).read())
    (fake / "schema").mkdir()
    (fake / "schema" / "trace-v1.schema.json").write_text(
        open(os.path.join(real, "schema", "trace-v1.schema.json")).read())
    (fake / "trace_cpp.py").write_text(
        "import json, sys\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "json.dump({'version': 1, 'status': 'finished', 'steps': [], 'html': '<img onerror=x>'},"
        " open(out, 'w'))\n")
    os.chmod(fake, 0o755)
    for f in fake.rglob("*"):
        os.chmod(f, 0o755 if f.is_dir() else 0o644)
    os.chmod(tmp_path, 0o755)
    r = run_trace_job("int main() {}\n", engine_dir=str(fake), entry="trace_cpp.py")
    assert r["status"] == "invalid_trace", r
    assert r["trace"] is None and "html" in r["trace_error"]


# ------------------------------------- tìm ra khi test bước 3 (09/12/2026) ----

def test_windows_line_endings_are_normalized():
    # Code và input dán từ Windows (CRLF) hay CR đơn lẻ từng bị báo invalid_trace: engine
    # đọc file ở chế độ text nên trace["code"] khác code đã gửi.
    code = SUM_CODE.replace("\n", "\r\n")
    r = run_trace_job(code, "4\r\n1 2 3 4\r\n")
    assert r["status"] == "ok", r
    t = r["trace"]
    assert t["code"] == SUM_CODE and t["input"] == "4\n1 2 3 4\n"
    assert r["program_stdout"] == "10\n"
    r = run_trace_job("int main() {\r    return 0;\r}\r")
    assert r["status"] == "ok", r
    assert r["trace"]["status"] == "finished"


def test_lone_surrogate_is_rejected_not_raised():
    # JSON cho phép "\ud800"; trước đây run_trace_job ném UnicodeEncodeError (làm sập worker).
    r = run_trace_job("int main() {} // \ud800\n")
    assert r["status"] == "rejected" and "Unicode" in r["reason"]
    r = run_trace_job(SUM_CODE, "\udfff")
    assert r["status"] == "rejected"
    assert run_trace_job(b"int main() {}")["status"] == "rejected"


MEM_HOG = """#include <vector>
#include <iostream>
int main() {
    std::vector<char> v(3000000000LL, 1);
    std::cout << (int)v[12345];
}
"""


def test_memory_limit_reported_with_partial_trace():
    # Từng bị báo status "ok" + trace "finished" (output rỗng) dù cgroup đã OOM-kill.
    r = run_trace_job(MEM_HOG)
    assert r["status"] == "memory_limit", r["status"]
    assert r["sandbox"]["oom_killed"] is True
    t = r["trace"]
    assert t is not None and t["status"] == "runtime_error" and t["stopped_line"] == 4
    ok = run_trace_job(MEM_HOG.replace("3000000000LL", "300000000"))  # 300 MB: hợp lệ
    assert ok["status"] == "ok" and ok["trace"]["status"] == "finished", ok["status"]


def test_endless_output_is_output_limit_not_tracer_error():
    # Từng làm đầy /tmp (64 MB) trước khi chạm RLIMIT_FSIZE (64 MiB), tracer không ghi được
    # trace và báo tracer_error ("No space left on device").
    code = "#include <iostream>\nint main() {\n    while (true)\n        std::cout << 1234567890;\n}\n"
    r = run_trace_job(code)
    assert r["status"] == "ok", r["status"]
    t = r["trace"]
    assert t["status"] == "runtime_error" and "SIGXFSZ" in t["error"], t["error"]
    assert t["stopped_line"] == 4 and t["stdout_truncated"] is True
    assert len(r["program_stdout"]) == 64 * 1024
    assert r["sandbox"]["wall_s"] < 15


# ---------------------------------------------------------- dọn dẹp ----

def _outer_pids():
    pids = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                with open(f"/proc/{d}/cmdline", "rb") as f:
                    args = f.read().split(b"\0")
            except OSError:
                continue
            # Chỉ khớp `python ... /đường/dẫn/_jail_init.py config.json`, không khớp shell nào
            # tình cờ có chuỗi này trong dòng lệnh.
            if (b"python" in os.path.basename(args[0])
                    and any(a.endswith(b"/_jail_init.py") for a in args[1:5])):
                pids.append(int(d))
    return pids


def test_cleanup_stale_after_outer_killed(binaries):
    from cpviz_sandbox import cleanup_stale
    from cpviz_sandbox.jail import _cgroup_job_dirs

    # Outer bị SIGKILL giữa chừng (vd. OOM killer của máy): jail chết theo PDEATHSIG nhưng
    # cgroup của job ở lại. cleanup_stale phải dọn được, và không đụng job đang chạy.
    box = {}
    th = threading.Thread(target=lambda: box.setdefault("r", run_bin(binaries, "sleep_forever")))
    th.start()
    for _ in range(100):
        if _cgroup_job_dirs() and _outer_pids():
            break
        time.sleep(0.05)
    time.sleep(0.3)
    for pid in _outer_pids():
        os.kill(pid, 9)
    th.join(timeout=30)
    assert box["r"].infra_error, box["r"]
    time.sleep(0.5)
    assert not host_procs_of_uid(), "jail phải chết theo outer"
    left = _cgroup_job_dirs()

    assert left, "outer bị giết thì cgroup phải còn sót (điều cần dọn)"

    live = {}
    th = threading.Thread(target=lambda: live.setdefault(
        "r", run_bin(binaries, "sleep_forever", limits=RUN_LIMITS.with_(wall_s=2.0))))
    th.start()
    running = []
    for _ in range(100):
        running = [p for p in _cgroup_job_dirs() if p not in left]
        if running and host_procs_of_uid():
            break
        time.sleep(0.05)
    assert running and host_procs_of_uid(), "job thứ hai phải đang chạy"
    removed = cleanup_stale(min_age_s=0)  # đang có job chạy song song
    assert all(os.path.isdir(p) for p in running), "không được xoá cgroup của job đang chạy"
    th.join()
    assert live["r"].verdict == "timeout" and not live["r"].infra_error, live["r"].summary()
    assert removed["cgroups"] == len(left)
    assert not _cgroup_job_dirs()

def test_zz_nothing_left_behind():
    assert_no_leftovers()
    jobs = os.path.join(tempfile.gettempdir(), "cpviz-jobs")
    assert not os.listdir(jobs) if os.path.isdir(jobs) else True
    for d in ("/sys/fs/cgroup/memory/cpviz", "/sys/fs/cgroup/pids/cpviz", "/sys/fs/cgroup/cpviz"):
        if os.path.isdir(d):
            assert not [x for x in os.listdir(d) if x.startswith("job-")], d
