"""Chạy song song, chạy lặp và worker bị giết giữa chừng: kiểm tra kết quả đúng và không sót.

Chạy (từ gốc repo): sudo python3 sandbox/tests/stress/concurrency_cases.py [thư mục sandbox]
Mất khoảng 3 phút (có một lần chờ 40 giây để jail của worker bị giết tự kết thúc).
"""
import os
import signal
import subprocess
import sys
import textwrap
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SANDBOX = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, SANDBOX)
sys.path.insert(0, HERE)
from cpviz_sandbox.job import run_trace_job  # noqa: E402
from hostile_cases import host_state  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(SANDBOX))
SEG = open(os.path.join(ROOT, "samples/segment_tree.cpp")).read()
SEG_IN = open(os.path.join(ROOT, "samples/segment_tree.in")).read()
H = "#include <bits/stdc++.h>\nusing namespace std;\n"
BAD = {
    "fork bomb": (H + "#include <unistd.h>\nint main(){ while (true) fork(); }", ""),
    "3 GB RAM": (H + "int main(){\n vector<char> v(3000000000LL, 1);\n cout << (int)v[1];\n}\n", ""),
    "vòng lặp vô hạn": (H + "int main(){ long long i = 0; while (true) i++; }", ""),
    "in vô hạn": (H + "int main(){ string s(1 << 16, 'x'); while (true) cout << s; }", ""),
}
fails = 0


def outer_pids():
    """pid của `python ... /_jail_init.py config.json` (không khớp shell tình cờ chứa chuỗi này)."""
    pids = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/cmdline", "rb") as f:
                args = f.read().split(b"\0")
        except OSError:
            continue
        if b"python" in os.path.basename(args[0]) and any(a.endswith(b"/_jail_init.py") for a in args[1:5]):
            pids.append(int(d))
    return pids


def report(name, ok, info=""):
    global fails
    fails += not ok
    print(("OK   " if ok else "FAIL ") + f"{name:<52} {info}")


def parallel(jobs):
    out = [None] * len(jobs)

    def run(i, code, stdin):
        t0 = time.time()
        r = run_trace_job(code, stdin)
        out[i] = (r, time.time() - t0)

    ths = [threading.Thread(target=run, args=(i, c, s)) for i, (c, s) in enumerate(jobs)]
    t0 = time.time()
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return out, time.time() - t0


def seg_ok(r):
    return r["status"] == "ok" and r["program_stdout"] == "6\n14\n" and r["trace"]["status"] == "finished"


def clean(label):
    time.sleep(0.3)
    st = host_state()
    ok = not (st["procs"] or st["cgroups"] or st["mounts"] or st["jobs"])
    report(f"không sót gì sau: {label}", ok, "" if ok else str(st))


def main():
    # 1. Đo một lượt đơn để so
    r = run_trace_job(SEG, SEG_IN)
    single = r["sandbox"]["wall_s"]
    report("1 lượt segment_tree (mốc)", seg_ok(r), f"{single:.2f}s")

    # 2. 3 và 6 lượt song song
    for n in (3, 6):
        res, total = parallel([(SEG, SEG_IN)] * n)
        ok = all(seg_ok(x[0]) for x in res)
        walls = sorted(x[1] for x in res)
        report(f"{n} lượt song song đều đúng", ok,
               f"tổng {total:.1f}s, mỗi lượt {walls[0]:.1f}–{walls[-1]:.1f}s, ≈{n / total * 60:.0f} lượt/phút")
    clean("chạy song song")

    # 3. Lượt phá hoại chạy cùng lúc với lượt hợp lệ
    jobs = list(BAD.values()) + [(SEG, SEG_IN)] * 2
    res, total = parallel(jobs)
    good = [x for x in res[len(BAD):]]
    ok = all(seg_ok(x[0]) for x in good)
    report("lượt hợp lệ vẫn đúng khi chạy cạnh 4 lượt phá hoại", ok,
           f"lượt hợp lệ {', '.join(f'{x[1]:.1f}s' for x in good)}; phá hoại: "
           + ", ".join(f"{k}={x[0]['status']}/{(x[0]['trace'] or {}).get('status')}" for k, x in zip(BAD, res)))
    clean("phá hoại song song")

    # 4. 40 lượt liên tiếp: rò fd/mount/cgroup/thư mục?
    fd0 = len(os.listdir("/proc/self/fd"))
    small = H + "int main(){ int a, b; cin >> a >> b; cout << a + b; }"
    t0 = time.time()
    bad = 0
    for i in range(40):
        r = run_trace_job(small, f"{i} 1\n")
        bad += not (r["status"] == "ok" and r["program_stdout"] == str(i + 1))
    fd1 = len(os.listdir("/proc/self/fd"))
    report("40 lượt liên tiếp đều đúng, không rò fd", bad == 0 and fd1 <= fd0,
           f"{time.time() - t0:.0f}s, fd {fd0}->{fd1}, sai {bad}")
    clean("40 lượt liên tiếp")

    # 5. Worker (tiến trình Python gọi run_trace_job) bị SIGKILL giữa chừng
    child = textwrap.dedent(f"""
        import sys; sys.path.insert(0, {SANDBOX!r})
        from cpviz_sandbox.job import run_trace_job
        run_trace_job({BAD['vòng lặp vô hạn'][0]!r}, "")
    """)
    p = subprocess.Popen([sys.executable, "-c", child])
    time.sleep(3)
    p.kill()
    p.wait()
    time.sleep(1)
    st_now = host_state()
    time.sleep(40)  # outer chạy tiếp tới hết hạn 30 s rồi tự dọn
    st_late = host_state()
    report("worker bị SIGKILL: jail tự kết thúc trong ≤ 30 s",
           not st_late["procs"] and not st_late["cgroups"] and not st_late["mounts"],
           f"ngay sau: {len(st_now['procs'])} tiến trình, {len(st_now['cgroups'])} cgroup; sau 40 s: "
           f"{len(st_late['procs'])} tiến trình, {len(st_late['cgroups'])} cgroup, "
           f"{len(st_late['jobs'])} thư mục job sót")

    # 6. Tiến trình outer (_jail_init) bị SIGKILL giữa chừng (vd. OOM killer của máy chủ)
    th = threading.Thread(target=lambda: run_trace_job(BAD["vòng lặp vô hạn"][0], ""))
    th.start()
    time.sleep(3)
    outer = outer_pids()
    for pid in outer:
        os.kill(pid, signal.SIGKILL)
    th.join()
    time.sleep(1)
    st = host_state()
    report("outer bị SIGKILL: cả namespace chết theo", not st["procs"] and not st["mounts"],
           f"đã giết {len(outer)} outer; còn {len(st['procs'])} tiến trình, {len(st['cgroups'])} cgroup sót, "
           f"{len(st['jobs'])} thư mục job")
    # 7. cleanup_stale dọn phần sót của hai ca trên
    from cpviz_sandbox import cleanup_stale
    removed = cleanup_stale(min_age_s=0)
    st = host_state()
    report("cleanup_stale dọn hết phần sót", not (st["cgroups"] or st["jobs"] or st["procs"]),
           f"đã xoá {removed}; còn {st}")
    print(f"\n{'Tất cả qua' if not fails else f'{fails} ca FAIL'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
