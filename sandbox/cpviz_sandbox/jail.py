"""API phía host: chạy một lệnh trong jail dùng một lần và trả kết quả.

    from cpviz_sandbox import run_in_jail, RUN_LIMITS
    r = run_in_jail(["./prog"], files={"prog": (binary, 0o755)}, limits=RUN_LIMITS)
    r.verdict, r.stdout, r.wall_s

Yêu cầu: Linux, chạy bằng root (hoặc container có CAP_SYS_ADMIN), libseccomp2.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass, field

from . import _jail_init
from .limits import Limits, RUN_LIMITS

INIT_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_jail_init.py")


def _init_python() -> str:
    """Trình thông dịch chạy _jail_init.py.

    Sau chroot, tiến trình con chỉ thấy /usr của host (chỉ đọc). Nếu stdlib của trình thông
    dịch nằm ngoài /usr (vd. /opt/hostedtoolcache của actions/setup-python, hay một Python tự
    cài ở /opt), mọi module nạp muộn sau chroot sẽ thiếu: Python 3.14 nạp `warnings` muộn nên
    jail báo setup_error "No module named 'warnings'". Thứ tự: CPVIZ_JAIL_PYTHON, rồi
    sys.executable nếu stdlib nằm dưới /usr, rồi /usr/bin/python3.
    """
    import sysconfig

    env = os.environ.get("CPVIZ_JAIL_PYTHON")
    if env:
        return env
    stdlib = os.path.realpath(sysconfig.get_paths().get("stdlib", ""))
    if stdlib.startswith("/usr/"):
        return sys.executable
    for cand in ("/usr/bin/python3", "/usr/local/bin/python3"):
        if os.access(cand, os.X_OK):
            return cand
    return sys.executable


INIT_PYTHON = _init_python()
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
STD_CAP = 64 * 1024  # giữ tối đa 64 KiB stdout/stderr


class SandboxUnavailable(RuntimeError):
    """Máy này không dựng được jail (thiếu quyền root/namespace...)."""


@dataclass
class JailResult:
    exit_code: int | None = None       # âm = bị signal giết (vd. -9)
    timed_out: bool = False
    wall_s: float | None = None
    cpu_s: float | None = None
    max_rss_kb: int | None = None
    mem_peak_bytes: int | None = None
    oom_killed: bool = False
    cgroup: str | None = None
    stdout: bytes = b""
    stderr: bytes = b""
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    outputs: dict[str, bytes] = field(default_factory=dict)
    output_issues: dict[str, str] = field(default_factory=dict)
    setup_error: str | None = None
    infra_error: str | None = None
    limits: dict = field(default_factory=dict)

    @property
    def signal(self) -> int | None:
        return -self.exit_code if self.exit_code is not None and self.exit_code < 0 else None

    @property
    def verdict(self) -> str:
        """ok | runtime_error | timeout | cpu_limit | memory_limit | output_limit | setup_error | infra_error"""
        if self.infra_error:
            return "infra_error"
        if self.setup_error:
            return "setup_error"
        if self.timed_out:
            return "timeout"
        sig = self.signal
        cpu_cap = self.limits.get("cpu_s")
        if sig == signal.SIGXCPU or (sig == signal.SIGKILL and cpu_cap and self.cpu_s
                                     and self.cpu_s >= cpu_cap - 0.05):
            return "cpu_limit"
        if sig == signal.SIGXFSZ:
            return "output_limit"
        if self.oom_killed:
            return "memory_limit"
        if self.exit_code == 0:
            return "ok"
        return "runtime_error"

    def summary(self) -> dict:
        return {
            "verdict": self.verdict, "exit_code": self.exit_code, "wall_s": self.wall_s,
            "cpu_s": self.cpu_s, "mem_peak_mb": (round(self.mem_peak_bytes / 2**20, 1)
                                                  if self.mem_peak_bytes else None),
            "oom_killed": self.oom_killed, "cgroup": self.cgroup,
            "stdout_truncated": self.stdout_truncated, "output_issues": self.output_issues,
            "setup_error": self.setup_error, "infra_error": self.infra_error,
        }


def _check_name(name: str) -> str:
    if not SAFE_NAME.match(name) or name in ("_stdout", "_stderr"):
        raise ValueError(f"tên file không hợp lệ: {name!r}")
    return name


def run_in_jail(argv: list[str], *, files: dict | None = None, stdin: bytes | None = None,
                outputs: dict[str, int] | None = None, limits: Limits = RUN_LIMITS,
                ro_binds: list[tuple[str, str]] | None = None, env: dict | None = None,
                uid: int = 65534, require_cgroup: bool = False, seccomp: bool = True,
                jobs_dir: str | None = None) -> JailResult:
    """Chạy `argv` (cwd=/box) trong jail mới, rồi xoá sạch jail.

    files:    {tên: bytes | (bytes, mode)} chép vào /box trước khi chạy
    stdin:    nội dung stdin (lưu thành /box/_stdin)
    outputs:  {tên file trong /box: số byte tối đa} được chép ra sau khi chạy
    ro_binds: [(thư mục host, đường dẫn trong jail)] gắn chỉ đọc, vd. engine
    """
    if sys.platform != "linux":
        raise SandboxUnavailable("chỉ hỗ trợ Linux")
    if os.geteuid() != 0:
        raise SandboxUnavailable("cần chạy bằng root (hoặc container có CAP_SYS_ADMIN)")

    base = jobs_dir or os.path.join(tempfile.gettempdir(), "cpviz-jobs")
    os.makedirs(base, mode=0o700, exist_ok=True)
    job_id = uuid.uuid4().hex[:16]
    job_dir = tempfile.mkdtemp(prefix=f"{job_id}-", dir=base)
    os.chmod(job_dir, 0o700)
    in_dir, out_dir, root = (os.path.join(job_dir, d) for d in ("in", "out", "root"))
    for d in (in_dir, out_dir, root):
        os.mkdir(d, 0o700)

    try:
        file_specs = []
        for name, content in (files or {}).items():
            data, mode = content if isinstance(content, tuple) else (content, 0o644)
            src = os.path.join(in_dir, _check_name(name))
            with open(src, "wb") as f:
                f.write(data)
            file_specs.append({"name": name, "src": src, "mode": mode})
        stdin_name = None
        if stdin is not None:
            stdin_name = "_stdin"
            src = os.path.join(in_dir, stdin_name)
            with open(src, "wb") as f:
                f.write(stdin)
            file_specs.append({"name": stdin_name, "src": src, "mode": 0o444})

        wanted = {"_stdout": STD_CAP, "_stderr": STD_CAP}
        for name, cap in (outputs or {}).items():
            wanted[_check_name(name)] = int(cap)

        binds = []
        for src, dst in ro_binds or []:
            if not os.path.isdir(src):
                raise ValueError(f"ro_bind không tồn tại: {src}")
            if not dst.startswith("/") or ".." in dst.split("/") or dst.rstrip("/") in (
                    "", "/box", "/tmp", "/proc", "/dev", "/usr", "/etc"):
                raise ValueError(f"đích ro_bind không hợp lệ: {dst}")
            binds.append([os.path.abspath(src), dst])

        cfg = {
            "argv": list(argv), "env": env or {}, "uid": uid, "root": root,
            "out_dir": out_dir, "files": file_specs, "stdin_name": stdin_name,
            "outputs": wanted, "ro_binds": binds, "limits": limits.to_dict(),
            "box_mb": limits.box_mb, "tmp_mb": limits.tmp_mb, "inodes": limits.inodes,
            "cgroup_name": f"job-{job_id}", "require_cgroup": require_cgroup,
            "seccomp": seccomp,
        }
        cfg_path = os.path.join(job_dir, "config.json")
        with open(cfg_path, "w") as f:
            json.dump(cfg, f)

        proc = subprocess.Popen([INIT_PYTHON, "-I", "-S", INIT_SCRIPT, cfg_path],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, start_new_session=True)
        try:
            out, err = proc.communicate(timeout=limits.wall_s + 15)
        except subprocess.TimeoutExpired:
            # Lưới an toàn cuối: outer treo. Giết outer → pid 1 nhận PDEATHSIG.
            proc.kill()
            out, err = proc.communicate()
            cg = _jail_init.Cgroup.existing(cfg["cgroup_name"])
            if cg:
                cg.destroy()
            return JailResult(infra_error="outer không phản hồi, đã giết", timed_out=True,
                              limits=limits.to_dict())

        try:
            raw = json.loads(out.decode().strip().splitlines()[-1])
        except (IndexError, ValueError):
            return JailResult(infra_error=f"outer lỗi: {err.decode(errors='replace')[-2000:]}",
                              limits=limits.to_dict())

        res = JailResult(
            exit_code=raw.get("exit_code"), timed_out=raw.get("timed_out", False),
            wall_s=raw.get("wall_s"), cpu_s=raw.get("cpu_s"), max_rss_kb=raw.get("max_rss_kb"),
            mem_peak_bytes=raw.get("mem_peak_bytes"), oom_killed=raw.get("oom_killed", False),
            cgroup=raw.get("cgroup"), setup_error=raw.get("setup_error"),
            infra_error=raw.get("infra_error"), limits=limits.to_dict(),
        )
        issues = dict(raw.get("output_issues") or {})
        for name in wanted:
            path = os.path.join(out_dir, name)
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    data = f.read()
                if name == "_stdout":
                    res.stdout, res.stdout_truncated = data, issues.pop(name, None) == "truncated"
                elif name == "_stderr":
                    res.stderr, res.stderr_truncated = data, issues.pop(name, None) == "truncated"
                else:
                    res.outputs[name] = data
            else:
                issues.setdefault(name, "missing")
        issues.pop("_stdout", None)
        issues.pop("_stderr", None)
        res.output_issues = issues
        return res
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


def bootstrap_cgroup_v2(parent: str = "/sys/fs/cgroup/cpviz") -> bool:
    """Gọi một lần khi worker khởi động trong container (cgroup v2, cgroupns riêng).

    Luật "không có tiến trình ở nút trong" của cgroup v2: muốn bật controller cho
    thư mục con thì gốc không được chứa tiến trình. Hàm này dời mọi tiến trình của
    container vào /sys/fs/cgroup/init rồi bật memory + pids cho `parent`.
    Chưa chạy thử được trên máy dựng bản này (máy dùng cgroup v1).
    """
    if _jail_init.cgroup_version() != 2:
        return False
    root = "/sys/fs/cgroup"
    init = os.path.join(root, "init")
    os.makedirs(init, exist_ok=True)
    with open(os.path.join(root, "cgroup.procs")) as f:
        pids = f.read().split()
    for pid in pids:
        try:
            with open(os.path.join(init, "cgroup.procs"), "w") as f:
                f.write(pid)
        except OSError:
            pass
    with open(os.path.join(root, "cgroup.subtree_control"), "w") as f:
        f.write("+memory +pids")
    os.makedirs(parent, exist_ok=True)
    with open(os.path.join(parent, "cgroup.subtree_control"), "w") as f:
        f.write("+memory +pids")
    return True


def _cgroup_job_dirs() -> list[str]:
    ver = _jail_init.cgroup_version()
    if ver == 2:
        parents = ["/sys/fs/cgroup/cpviz"]
    elif ver == 1:
        parents = ["/sys/fs/cgroup/memory/cpviz", "/sys/fs/cgroup/pids/cpviz"]
    else:
        return []
    out = []
    for parent in parents:
        try:
            names = os.listdir(parent)
        except OSError:
            continue
        out += [os.path.join(parent, n) for n in names if n.startswith("job-")]
    return out


def cleanup_stale(jobs_dir: str | None = None, min_age_s: float = 120.0) -> dict:
    """Dọn phần sót lại khi worker hoặc tiến trình outer bị giết giữa chừng.

    - cgroup `job-*` không còn tiến trình nào và đã tạo hơn `min_age_s` giây (outer bị
      SIGKILL trước khi kịp xoá; jail bên trong đã chết theo PDEATHSIG);
    - thư mục job trong `jobs_dir` cũ hơn `min_age_s` giây (tiến trình Python gọi
      run_in_jail bị giết nên không tới được `finally`).
    Mount của jail nằm trong mount namespace riêng của outer nên tự mất theo outer.

    An toàn khi đang có job khác chạy: một job sống luôn có tiến trình trong cgroup và
    không kéo dài quá wall_s + 15 giây. Nên gọi khi worker khởi động và định kỳ sau đó.
    """
    now = time.time()
    removed = {"cgroups": 0, "job_dirs": 0}
    for path in _cgroup_job_dirs():
        try:
            if now - os.stat(path).st_mtime < min_age_s:
                continue
            with open(os.path.join(path, "cgroup.procs")) as f:
                if f.read().strip():
                    continue
            os.rmdir(path)
            removed["cgroups"] += 1
        except OSError:
            pass
    base = jobs_dir or os.path.join(tempfile.gettempdir(), "cpviz-jobs")
    try:
        names = os.listdir(base)
    except OSError:
        names = []
    for name in names:
        path = os.path.join(base, name)
        try:
            if now - os.lstat(path).st_mtime < min_age_s:
                continue
        except OSError:
            continue
        shutil.rmtree(path, ignore_errors=True)
        removed["job_dirs"] += not os.path.exists(path)
    return removed
