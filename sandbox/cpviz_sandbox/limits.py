"""Giới hạn tài nguyên cho một lần chạy trong jail."""
from dataclasses import asdict, dataclass, replace

MiB = 1 << 20
GiB = 1 << 30


@dataclass(frozen=True)
class Limits:
    wall_s: float = 30.0          # thời gian thực tối đa cho cả lần chạy (giết cả namespace)
    cpu_s: int = 20               # RLIMIT_CPU, tính riêng cho từng tiến trình
    mem_bytes: int = 1 * GiB      # cgroup: tổng RAM của mọi tiến trình trong jail (gồm cả tmpfs)
    as_bytes: int = 4 * GiB       # RLIMIT_AS cho từng tiến trình (lưới an toàn khi không có cgroup)
    pids: int = 64                # cgroup pids.max
    nproc: int = 512              # RLIMIT_NPROC (tính theo uid toàn máy, nên đặt rộng)
    fsize_bytes: int = 64 * MiB   # RLIMIT_FSIZE: cỡ tối đa một file được ghi
    nofile: int = 256             # số file mở đồng thời
    stack_bytes: int = 256 * MiB  # stack: CP hay đệ quy sâu
    box_mb: int = 128             # tmpfs /box (code, input, binary, trace, stdout)
    tmp_mb: int = 64              # tmpfs /tmp (file tạm của g++)
    inodes: int = 4096            # số file tối đa trong /box và trong /tmp (mỗi inode tốn RAM kernel)

    def to_dict(self):
        return asdict(self)

    def with_(self, **kw):
        return replace(self, **kw)


# Biên dịch + chạy tracer gdb trên một bài CP cỡ nhỏ.
# fsize 20 MiB: lớn hơn trace (tracer dừng ở ~12 MiB) và file tạm của g++ (vài MB), nhưng
# nhỏ hơn /tmp 64 MB. Nhờ vậy chương trình in vô hạn bị SIGXFSZ ("vượt giới hạn output")
# trước khi /tmp đầy; nếu /tmp đầy trước, tracer không ghi được trace và báo lỗi hệ thống.
TRACE_LIMITS = Limits(fsize_bytes=20 * MiB)

# Chạy thẳng một binary (dùng trong test phá hoại, không có gdb).
RUN_LIMITS = Limits(wall_s=5.0, cpu_s=3, mem_bytes=256 * MiB, as_bytes=512 * MiB,
                    pids=32, fsize_bytes=8 * MiB, box_mb=32, tmp_mb=16)
