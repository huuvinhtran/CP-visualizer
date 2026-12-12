#!/usr/bin/env python3
"""Tiến trình dựng jail cho MỘT lần chạy code người dùng.

Được `jail.py` gọi bằng:  python3 -I -S _jail_init.py <config.json>
Chạy với quyền root (cần CAP_SYS_ADMIN để tạo namespace/mount). Chỉ dùng thư viện
chuẩn và tự chứa (không import gì trong package) vì chạy ở chế độ -I.

Cấu trúc tiến trình:

    host (jail.py)
      └─ outer  (file này)  : tạo cgroup, unshare mount/net/ipc/uts/pid, dựng rootfs,
         │                    chờ có giới hạn thời gian, chép output ra ngoài, dọn dẹp
         └─ pid 1 (ns mới)  : mount /proc, fork rồi gặt mọi tiến trình
            └─ child        : rlimit → chroot → bỏ quyền root → no_new_privs → seccomp → exec

Code người dùng, g++, gdb và tracer đều chạy trong `child`, tức là cùng bị cô lập.
Vì vậy mọi thứ đi ra (trace.json, stdout) đều phải coi là KHÔNG tin cậy.

In ra stdout đúng một dòng JSON kết quả.
"""
import ctypes
import json
import os
import resource
import select
import shutil
import signal
import stat
import sys
import time
import warnings  # noqa: F401  nạp trước chroot: Python 3.14 nạp module này muộn (xem jail._init_python)

libc = ctypes.CDLL(None, use_errno=True)

MS_RDONLY, MS_NOSUID, MS_NODEV, MS_NOEXEC = 1, 2, 4, 8
MS_REMOUNT, MS_BIND, MS_REC, MS_PRIVATE = 32, 4096, 16384, 1 << 18
MNT_DETACH = 2
PR_SET_PDEATHSIG, PR_SET_NO_NEW_PRIVS = 1, 38

# Syscall bị chặn cho code trong jail. Phần lớn đã thất bại vì tiến trình không phải
# root, nhưng chặn bằng seccomp thu hẹp bề mặt tấn công vào kernel.
# Không chặn ptrace/personality/process_vm_*: gdb cần chúng.
SECCOMP_DENY_EPERM = [
    "mount", "umount2", "pivot_root", "chroot", "unshare", "setns", "bpf",
    "keyctl", "add_key", "request_key", "perf_event_open", "kexec_load",
    "kexec_file_load", "init_module", "finit_module", "delete_module", "reboot",
    "swapon", "swapoff", "acct", "settimeofday", "clock_settime", "clock_adjtime",
    "adjtimex", "iopl", "ioperm", "userfaultfd", "open_by_handle_at",
    "name_to_handle_at", "fanotify_init", "lookup_dcookie", "quotactl", "syslog",
    "vhangup", "io_uring_setup", "io_uring_enter", "io_uring_register",
    "move_mount", "open_tree", "fsopen", "fsconfig", "fsmount", "fspick",
    "mount_setattr", "nfsservctl", "uselib", "sysfs",
]
# clone3 nhận cờ qua con trỏ nên seccomp không lọc được; trả ENOSYS để glibc lùi về
# clone(). Tạo user namespace từ trong chroot vốn đã bị kernel từ chối (EPERM).
SECCOMP_DENY_ENOSYS = ["clone3"]


def _check(ret, what):
    if ret != 0:
        err = ctypes.get_errno()
        raise OSError(err, f"{what}: {os.strerror(err)}")


def _b(s):
    return s.encode() if isinstance(s, str) else s


def mount(src, tgt, fstype=None, flags=0, data=None):
    _check(libc.mount(_b(src), _b(tgt), _b(fstype), ctypes.c_ulong(flags), _b(data)),
           f"mount {src} -> {tgt}")


def umount(tgt):
    libc.umount2(_b(tgt), MNT_DETACH)


def prctl(option, arg2):
    _check(libc.prctl(option, ctypes.c_ulong(arg2), ctypes.c_ulong(0),
                      ctypes.c_ulong(0), ctypes.c_ulong(0)), f"prctl({option})")


def bind(src, tgt, ro=True, flags=MS_NOSUID | MS_NODEV):
    mount(src, tgt, None, MS_BIND | MS_REC)
    mount(None, tgt, None, MS_BIND | MS_REMOUNT | flags | (MS_RDONLY if ro else 0))


# ---------------------------------------------------------------- cgroup ----

def _write(path, value):
    with open(path, "w") as f:
        f.write(str(value))


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def cgroup_version():
    """2, 1 hoặc None, dựa trên kiểu filesystem mount ở /sys/fs/cgroup."""
    try:
        with open("/proc/self/mounts") as f:
            mounts = [line.split() for line in f]
    except OSError:
        return None
    for m in mounts:
        if len(m) > 2 and m[1] == "/sys/fs/cgroup" and m[2] == "cgroup2":
            return 2
    for m in mounts:
        if len(m) > 2 and m[1] == "/sys/fs/cgroup/memory" and m[2] == "cgroup":
            return 1
    return None


class Cgroup:
    """Giới hạn bộ nhớ và số tiến trình cho cả jail (v2 ưu tiên, v1 dự phòng)."""

    def __init__(self, version, paths):
        self.version = version
        self.paths = paths  # v2: [dir]; v1: [memory_dir, pids_dir]

    @classmethod
    def create(cls, name, mem_bytes, pids_max, parent_v2="/sys/fs/cgroup/cpviz"):
        ver = cgroup_version()
        if ver == 2:
            os.makedirs(parent_v2, exist_ok=True)
            ctl = _read(os.path.join(parent_v2, "cgroup.subtree_control")) or ""
            if "memory" not in ctl or "pids" not in ctl:
                # Cần thư mục cha đã bật controller (xem bootstrap_cgroup_v2 trong jail.py).
                _write(os.path.join(parent_v2, "cgroup.subtree_control"), "+memory +pids")
            path = os.path.join(parent_v2, name)
            os.mkdir(path)
            _write(os.path.join(path, "memory.max"), mem_bytes)
            if os.path.exists(os.path.join(path, "memory.swap.max")):
                _write(os.path.join(path, "memory.swap.max"), 0)
            _write(os.path.join(path, "pids.max"), pids_max)
            return cls(2, [path])
        if ver == 1:
            mem = os.path.join("/sys/fs/cgroup/memory/cpviz", name)
            pids = os.path.join("/sys/fs/cgroup/pids/cpviz", name)
            os.makedirs(mem)
            os.makedirs(pids)
            _write(os.path.join(mem, "memory.limit_in_bytes"), mem_bytes)
            memsw = os.path.join(mem, "memory.memsw.limit_in_bytes")
            if os.path.exists(memsw):
                _write(memsw, mem_bytes)
            _write(os.path.join(pids, "pids.max"), pids_max)
            return cls(1, [mem, pids])
        return None

    @classmethod
    def existing(cls, name, parent_v2="/sys/fs/cgroup/cpviz"):
        ver = cgroup_version()
        if ver == 2:
            return cls(2, [os.path.join(parent_v2, name)])
        if ver == 1:
            return cls(1, [os.path.join("/sys/fs/cgroup/memory/cpviz", name),
                           os.path.join("/sys/fs/cgroup/pids/cpviz", name)])
        return None

    def add(self, pid):
        for p in self.paths:
            _write(os.path.join(p, "cgroup.procs"), pid)

    def stats(self):
        out = {"cgroup": f"v{self.version}", "mem_peak_bytes": None, "oom_killed": False}
        if self.version == 2:
            peak = _read(os.path.join(self.paths[0], "memory.peak"))
            out["mem_peak_bytes"] = int(peak) if peak else None
            events = _read(os.path.join(self.paths[0], "memory.events")) or ""
            for line in events.splitlines():
                k, _, v = line.partition(" ")
                if k == "oom_kill" and int(v) > 0:
                    out["oom_killed"] = True
        else:
            peak = _read(os.path.join(self.paths[0], "memory.max_usage_in_bytes"))
            out["mem_peak_bytes"] = int(peak) if peak else None
            oom = _read(os.path.join(self.paths[0], "memory.oom_control")) or ""
            for line in oom.splitlines():
                k, _, v = line.partition(" ")
                if k == "oom_kill" and int(v) > 0:
                    out["oom_killed"] = True
            if not any(l.startswith("oom_kill ") for l in oom.splitlines()):
                fail = _read(os.path.join(self.paths[0], "memory.failcnt"))
                out["oom_killed"] = bool(fail and int(fail) > 0)
        return out

    def destroy(self):
        for p in self.paths:
            if not os.path.isdir(p):
                continue
            if self.version == 2 and os.path.exists(os.path.join(p, "cgroup.kill")):
                try:
                    _write(os.path.join(p, "cgroup.kill"), 1)
                except OSError:
                    pass
            for _ in range(200):
                procs = (_read(os.path.join(p, "cgroup.procs")) or "").split()
                for pid in procs:
                    try:
                        os.kill(int(pid), signal.SIGKILL)
                    except OSError:
                        pass
                try:
                    os.rmdir(p)
                    break
                except OSError:
                    time.sleep(0.01)


# --------------------------------------------------------------- rootfs ----

def build_root(cfg):
    """Dựng cây thư mục tối thiểu cho jail, trong mount namespace riêng của outer."""
    root, uid = cfg["root"], cfg["uid"]
    mount(None, "/", None, MS_REC | MS_PRIVATE)
    mount("tmpfs", root, "tmpfs", MS_NOSUID | MS_NODEV, "size=4m,mode=0755")

    def p(*parts):
        return os.path.join(root, *parts)

    # Chương trình hệ thống, chỉ đọc. /bin, /lib... trên Ubuntu mới là symlink vào /usr.
    os.mkdir(p("usr"))
    bind("/usr", p("usr"))
    for name in ("bin", "sbin", "lib", "lib32", "lib64", "libx32"):
        src = "/" + name
        if os.path.islink(src):
            os.symlink(os.readlink(src), p(name))
        elif os.path.isdir(src):
            os.mkdir(p(name))
            bind(src, p(name))

    # /etc tối thiểu: không lộ cấu hình/bí mật của máy chủ.
    os.mkdir(p("etc"))
    for name in ("ld.so.cache", "ld.so.conf"):
        if os.path.isfile("/etc/" + name):
            shutil.copyfile("/etc/" + name, p("etc", name))
    if os.path.isdir("/etc/ld.so.conf.d"):
        shutil.copytree("/etc/ld.so.conf.d", p("etc", "ld.so.conf.d"))
    if os.path.isdir("/etc/alternatives"):  # g++, python3... trỏ qua đây
        os.mkdir(p("etc", "alternatives"))
        bind("/etc/alternatives", p("etc", "alternatives"))
    with open(p("etc", "passwd"), "w") as f:
        f.write(f"root:x:0:0::/root:/usr/sbin/nologin\nsandbox:x:{uid}:{uid}::/box:/usr/sbin/nologin\n")
    with open(p("etc", "group"), "w") as f:
        f.write(f"root:x:0:\nsandbox:x:{uid}:\n")
    with open(p("etc", "hosts"), "w") as f:
        f.write("127.0.0.1 localhost\n")

    # /dev: chỉ vài thiết bị vô hại.
    os.mkdir(p("dev"))
    mount("tmpfs", p("dev"), "tmpfs", MS_NOSUID | MS_NOEXEC, "size=64k,mode=0755")
    for dev in ("null", "zero", "full", "random", "urandom"):
        open(p("dev", dev), "w").close()
        bind("/dev/" + dev, p("dev", dev), ro=False, flags=MS_NOSUID | MS_NOEXEC)
    os.symlink("/proc/self/fd", p("dev", "fd"))
    for i, name in enumerate(("stdin", "stdout", "stderr")):
        os.symlink(f"/proc/self/fd/{i}", p("dev", name))

    # Vùng ghi được: tmpfs có giới hạn dung lượng.
    os.mkdir(p("tmp"))
    # nr_inodes: tạo hàng triệu file rỗng không tốn dung lượng nhưng tốn RAM kernel (từng
    # ăn gần hết 1 GiB của jail); giới hạn số file để bị chặn sớm bằng ENOSPC.
    inodes = int(cfg.get("inodes", 4096))
    mount("tmpfs", p("tmp"), "tmpfs", MS_NOSUID | MS_NODEV,
          f"size={cfg['tmp_mb']}m,nr_inodes={inodes},mode=1777")
    os.mkdir(p("box"))
    mount("tmpfs", p("box"), "tmpfs", MS_NOSUID | MS_NODEV,
          f"size={cfg['box_mb']}m,nr_inodes={inodes},mode=0755")
    os.chown(p("box"), uid, uid)

    for src, dst in cfg.get("ro_binds", []):
        target = p(dst.lstrip("/"))
        os.makedirs(target, exist_ok=True)
        bind(src, target)

    os.mkdir(p("proc"))

    # Chép input vào /box.
    for item in cfg.get("files", []):
        name = item["name"]
        dst = p("box", name)
        shutil.copyfile(item["src"], dst)
        os.chmod(dst, item.get("mode", 0o644))
        os.chown(dst, uid, uid)

    # Gốc của jail chỉ đọc (các mount con /box, /tmp vẫn ghi được).
    mount(None, root, None, MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV)


# --------------------------------------------------------------- seccomp ----

def build_seccomp():
    lib = ctypes.CDLL("libseccomp.so.2", use_errno=True)
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add_array.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
                                           ctypes.c_uint, ctypes.c_void_p]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    allow = 0x7FFF0000
    ctx = lib.seccomp_init(allow)
    if not ctx:
        raise OSError("seccomp_init thất bại")

    def errno_action(e):
        return 0x00050000 | (e & 0xFFFF)

    added = 0
    for names, err in ((SECCOMP_DENY_EPERM, 1), (SECCOMP_DENY_ENOSYS, 38)):
        for name in names:
            nr = lib.seccomp_syscall_resolve_name(name.encode())
            if nr < 0:
                continue  # syscall không có trên kiến trúc này
            rc = lib.seccomp_rule_add_array(ctx, errno_action(err), nr, 0, None)
            if rc != 0:
                raise OSError(-rc, f"seccomp_rule_add({name})")
            added += 1
    return lib, ctx, added


# ------------------------------------------------------------ processes ----

def exec_child(cfg, err_w):
    """Chạy trong pid 1 sau fork: cô lập xong thì exec lệnh. Không bao giờ return."""
    root, uid = cfg["root"], cfg["uid"]
    lim = cfg["limits"]

    # stdin/stdout/stderr: file trong /box (bị giới hạn bởi RLIMIT_FSIZE và tmpfs).
    stdin_name = cfg.get("stdin_name")
    in_fd = os.open(os.path.join(root, "box", stdin_name) if stdin_name else "/dev/null",
                    os.O_RDONLY | os.O_NOFOLLOW)
    out_fds = []
    for name in ("_stdout", "_stderr"):
        fd = os.open(os.path.join(root, "box", name),
                     os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        os.fchown(fd, uid, uid)
        out_fds.append(fd)
    os.dup2(in_fd, 0)
    os.dup2(out_fds[0], 1)
    os.dup2(out_fds[1], 2)
    for fd in [in_fd] + out_fds:
        if fd > 2:
            os.close(fd)

    def setlim(res, value):
        resource.setrlimit(res, (value, value))

    # Mềm < cứng để kernel gửi SIGXCPU trước (phân biệt được "quá CPU" với SIGKILL khác).
    resource.setrlimit(resource.RLIMIT_CPU, (lim["cpu_s"], lim["cpu_s"] + 1))
    setlim(resource.RLIMIT_AS, lim["as_bytes"])
    setlim(resource.RLIMIT_FSIZE, lim["fsize_bytes"])
    setlim(resource.RLIMIT_NOFILE, lim["nofile"])
    setlim(resource.RLIMIT_NPROC, lim["nproc"])
    setlim(resource.RLIMIT_STACK, lim["stack_bytes"])
    setlim(resource.RLIMIT_CORE, 0)

    seccomp = build_seccomp() if cfg.get("seccomp", True) else None

    os.chroot(root)
    os.chdir("/box")
    os.setgroups([])
    os.setresgid(uid, uid, uid)
    os.setresuid(uid, uid, uid)
    if os.getuid() == 0 or os.geteuid() == 0:
        raise OSError("không bỏ được quyền root")
    prctl(PR_SET_NO_NEW_PRIVS, 1)
    if seccomp:
        lib, ctx, _ = seccomp
        rc = lib.seccomp_load(ctx)
        if rc != 0:
            raise OSError(-rc, "seccomp_load")

    # CPython bỏ qua SIGPIPE/SIGXFSZ, và SIG_IGN được giữ qua exec: trả về mặc định,
    # nếu không code người dùng vượt RLIMIT_FSIZE sẽ không bị dừng.
    for sig in signal.valid_signals():
        try:
            if signal.getsignal(sig) == signal.SIG_IGN:
                signal.signal(sig, signal.SIG_DFL)
        except (OSError, ValueError):
            pass
    signal.pthread_sigmask(signal.SIG_SETMASK, [])

    os.closerange(3, err_w)
    os.closerange(err_w + 1, 65536)
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": "/box",
        "TMPDIR": "/tmp",
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    env.update(cfg.get("env", {}))
    os.execvpe(cfg["argv"][0], cfg["argv"], env)


def pid1_main(cfg, go_r, status_w):
    prctl(PR_SET_PDEATHSIG, signal.SIGKILL)  # outer chết thì cả namespace chết theo
    if os.read(go_r, 1) != b"g":
        os._exit(1)
    os.close(go_r)
    mount("proc", os.path.join(cfg["root"], "proc"), "proc", MS_NOSUID | MS_NODEV | MS_NOEXEC)
    try:
        libc.sethostname(b"sandbox", 7)
    except Exception:
        pass

    err_r, err_w = os.pipe()
    os.set_inheritable(err_w, False)  # đóng khi exec thành công
    child = os.fork()
    if child == 0:
        os.close(err_r)
        try:
            exec_child(cfg, err_w)
        except BaseException as e:  # noqa: BLE001
            try:
                os.write(err_w, f"{type(e).__name__}: {e}".encode()[:2000])
            finally:
                os._exit(127)
    os.close(err_w)
    setup_error = b""
    while True:
        chunk = os.read(err_r, 4096)
        if not chunk:
            break
        setup_error += chunk
    os.close(err_r)

    report = {"setup_error": setup_error.decode(errors="replace") or None}
    # Gặt mọi tiến trình mồ côi; dừng khi tiến trình chính kết thúc. pid 1 thoát
    # thì kernel giết toàn bộ phần còn lại trong namespace.
    while True:
        try:
            pid, status, ru = os.wait4(-1, 0)
        except ChildProcessError:
            break
        if pid == child:
            report["exit_code"] = os.waitstatus_to_exitcode(status)
            report["cpu_s"] = round(ru.ru_utime + ru.ru_stime, 3)
            report["max_rss_kb"] = ru.ru_maxrss
            break
    os.write(status_w, json.dumps(report).encode())
    os._exit(0)


def collect_outputs(cfg):
    """Chép output ra host. Không theo symlink, chỉ nhận file thường, có giới hạn cỡ."""
    box = os.path.join(cfg["root"], "box")
    outdir = cfg["out_dir"]
    issues, sizes = {}, {}
    try:
        box_fd = os.open(box, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as e:
        return {"_all": f"box: {e}"}, sizes
    try:
        for name, cap in cfg["outputs"].items():
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=box_fd)
            except FileNotFoundError:
                issues[name] = "missing"
                continue
            except OSError as e:
                issues[name] = "symlink" if e.errno == 40 else f"open: {e.strerror}"
                continue
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    issues[name] = "not_regular_file"
                    continue
                data, remaining = [], cap + 1
                while remaining > 0:
                    chunk = os.read(fd, min(remaining, 1 << 20))
                    if not chunk:
                        break
                    data.append(chunk)
                    remaining -= len(chunk)
                blob = b"".join(data)
                if len(blob) > cap:
                    blob = blob[:cap]
                    issues[name] = "truncated"
                with open(os.path.join(outdir, name), "wb") as f:
                    f.write(blob)
                sizes[name] = len(blob)
            finally:
                os.close(fd)
    finally:
        os.close(box_fd)
    return issues, sizes


def main():
    with open(sys.argv[1]) as f:
        cfg = json.load(f)
    t0 = time.monotonic()
    result = {"infra_error": None, "timed_out": False}
    cg = None
    try:
        lim = cfg["limits"]
        try:
            cg = Cgroup.create(cfg["cgroup_name"], lim["mem_bytes"], lim["pids"],
                               cfg.get("cgroup_parent_v2", "/sys/fs/cgroup/cpviz"))
        except OSError as e:
            if cfg.get("require_cgroup"):
                raise
            result["cgroup_error"] = str(e)
        if cg is None and cfg.get("require_cgroup"):
            raise OSError("không có cgroup khả dụng")

        os.unshare(os.CLONE_NEWNS | os.CLONE_NEWNET | os.CLONE_NEWIPC
                   | os.CLONE_NEWUTS | os.CLONE_NEWPID)
        build_root(cfg)

        go_r, go_w = os.pipe()
        st_r, st_w = os.pipe()
        pid1 = os.fork()
        if pid1 == 0:
            os.close(go_w)
            os.close(st_r)
            try:
                pid1_main(cfg, go_r, st_w)
            except BaseException as e:  # noqa: BLE001
                os.write(st_w, json.dumps({"setup_error": f"pid1: {type(e).__name__}: {e}"}).encode())
            os._exit(1)
        os.close(go_r)
        os.close(st_w)
        if cg:
            cg.add(pid1)
        os.write(go_w, b"g")
        os.close(go_w)

        # Chờ pid 1 có giới hạn thời gian thực; quá hạn thì giết pid 1 → cả namespace chết.
        deadline = t0 + lim["wall_s"]
        pidfd = os.pidfd_open(pid1)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                os.kill(pid1, signal.SIGKILL)
                result["timed_out"] = True
                os.waitpid(pid1, 0)
                break
            ready, _, _ = select.select([pidfd], [], [], remaining)
            if ready:
                os.waitpid(pid1, 0)
                break
        os.close(pidfd)
        result["wall_s"] = round(time.monotonic() - t0, 3)

        raw = b""
        while True:
            chunk = os.read(st_r, 65536)
            if not chunk:
                break
            raw += chunk
        os.close(st_r)
        if raw:
            result.update(json.loads(raw))

        issues, sizes = collect_outputs(cfg)
        result["output_issues"] = issues
        result["output_sizes"] = sizes
        if cg:
            result.update(cg.stats())
    except Exception as e:  # noqa: BLE001
        result["infra_error"] = f"{type(e).__name__}: {e}"
    finally:
        if cg:
            cg.destroy()
    sys.stdout.write(json.dumps(result) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
