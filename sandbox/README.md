# CP Visualizer: sandbox worker (bước 3 của lộ trình)

Phần này chạy code C++ của người dùng **cùng với g++ và gdb tracer** trong một jail chỉ
dùng một lần: namespace riêng, cgroup giới hạn RAM và số tiến trình, seccomp, không mạng,
không root. Chỉ dùng thư viện chuẩn Python, đúng quy ước của bộ khởi đầu.

```
sandbox/
  cpviz_sandbox/
    _jail_init.py   dựng jail cho một lần chạy (namespace, rootfs, cgroup, seccomp)
    jail.py         API phía host: run_in_jail(...) -> JailResult
    job.py          run_trace_job(code, stdin): biên dịch + trace trong jail
    limits.py       giới hạn mặc định (TRACE_LIMITS, RUN_LIMITS)
    __main__.py     CLI: check / trace
  smoke_engine/     engine tối giản, chỉ dùng trong vài bài test sandbox
  tests/
    hostile/        13 chương trình phá hoại + 1 bài hợp lệ (đệ quy sâu)
    test_sandbox.py 26 bài test (6 bài chạy engine thật trong jail)
../worker/Dockerfile  image worker (Ubuntu 24.04 + g++ + gdb + libseccomp2)
```

## Chạy thử

Cần Linux, quyền root, `g++`, `gdb`, `python3` ≥ 3.12, `libseccomp2`.

```bash
cd sandbox
sudo python3 -m pytest tests -v                 # 26 bài test, khoảng 40–60 giây
sudo python3 -m cpviz_sandbox check             # tự kiểm tra nhanh
sudo python3 -m cpviz_sandbox trace /đường/dẫn/main.cpp --input /đường/dẫn/input.txt
```

Trong code:

```python
from cpviz_sandbox.job import run_trace_job
r = run_trace_job(code, stdin)          # {"status", "trace", "program_stdout", "sandbox", ...}
```

## Các lớp bảo vệ

| Lớp | Chặn được gì |
|---|---|
| PID namespace + pid 1 riêng | Không thấy và không đụng được tiến trình máy chủ; pid 1 thoát là mọi tiến trình con chết theo |
| Network namespace | Không ra mạng ngoài, không gọi được Redis/DB nội bộ, không có DNS |
| Mount namespace + chroot | Chỉ thấy `/usr` (chỉ đọc), `/etc` tối thiểu, `/dev` vô hại, `/box` và `/tmp` là tmpfs có giới hạn |
| Bỏ quyền root + `no_new_privs` | Chạy bằng uid 65534, không setuid hay mount được |
| seccomp (libseccomp, gọi qua ctypes) | Chặn mount, unshare, bpf, io_uring, kexec, module… `clone3` trả ENOSYS. **Không** chặn ptrace vì gdb cần |
| cgroup (v2, dự phòng v1) | Tổng RAM (gồm cả tmpfs) và số tiến trình của cả jail |
| rlimit | CPU từng tiến trình, cỡ file, số file mở, stack 256 MB cho đệ quy sâu |
| Hạn thời gian thực | Hết giờ thì giết pid 1, cả namespace chết theo |
| Chép output an toàn | `O_NOFOLLOW`, chỉ nhận file thường, có giới hạn cỡ, nên symlink hay FIFO không lừa được host |

**Quan trọng:** engine và gdb chạy trong jail cùng code người dùng, nên code độc hại có thể
làm giả trace. `trace.json` đi ra phải coi là dữ liệu không tin cậy: kiểm tra bằng JSON
Schema (bước 2), và frontend chỉ được hiển thị bằng `textContent`, không dùng `innerHTML`.

## Kết quả test phá hoại

Đo trên máy dựng (Linux 6.18, cgroup v1), với `RUN_LIMITS` (5 giây, 3 giây CPU, 256 MB, 32 tiến trình):

| Tấn công | Kết quả | Thời gian |
|---|---|---|
| Vòng lặp vô hạn ăn CPU | `cpu_limit` | 3,0 s |
| `sleep` mãi mãi | `timeout` | 5,0 s |
| Fork bomb | `timeout`, không còn tiến trình nào sót lại | 5,1 s |
| Đếm số lần fork | dừng ở 30 tiến trình | 0,07 s |
| Xin 8 GB RAM | `memory_limit` ở 256 MB | 0,17 s |
| In 1 GB ra stdout | `output_limit`, giữ lại 64 KB | 0,03 s |
| Ghi đầy đĩa | dừng ở 16 MB `/tmp`, 31 MB `/box` (No space left) | 0,04 s |
| `#include "/dev/zero"` khi biên dịch | `memory_limit` ở 1 GB | 0,45 s |
| Đọc file máy chủ, `/proc/1/root`, docker.sock | không thấy hoặc bị từ chối | |
| Kết nối mạng ngoài/nội bộ, DNS | Network is unreachable | |
| setuid, mount, unshare, chroot, ptrace pid 1, bpf, io_uring | Operation not permitted | |
| Symlink/FIFO trùng tên file output | bị từ chối, host không treo | |
| `kill(-1, SIGKILL)` | tiến trình cùng uid ngoài jail vẫn sống | |
| **Bài hợp lệ:** đệ quy 1 triệu tầng | `ok` | 0,10 s |
| **Bài hợp lệ:** trace gdb có `std::vector` | `ok`, pretty-printer STL đọc được | 1,0–1,4 s, 185–220 MB |

## Engine thật (bước 2, đã ghép)

`run_trace_job` mặc định dùng engine thật `engine/cpviz_engine` (trong ảnh Docker:
`/opt/cpviz/engine`, đặt qua `CPVIZ_ENGINE_DIR`); `smoke_engine/` chỉ còn cho các bài test
sandbox cũ. Engine được gắn chỉ đọc ở `/engine`, chạy
`python3 /engine/trace_cpp.py /box/main.cpp --input /box/input.txt --out /box/trace.json`
và ghi thêm `/box/program_stdout.txt`.

- Ngay sau khi ra khỏi jail, `trace.json` được kiểm tra bằng `validate_trace` của engine
  (nạp `schema.py` theo đường dẫn). Không hợp lệ thì `status = "invalid_trace"` và không
  trả trace. API vẫn phải kiểm tra lại ở phía nó.
- Input tối đa 64 KiB (phạm vi MVP), code tối đa 64 KiB.
- Vòng lặp vô hạn: tracer tự dừng sau 10 giây (luồng canh giờ gửi SIGINT, xem
  `engine/README.md`) và trả trace một phần kèm `stopped_line`, trước giới hạn 30 giây của
  jail. Đã kiểm chứng bằng `test_engine_infinite_loop_gives_partial_trace`.

## Hạn chế đã biết và việc tiếp theo

- **Docker:** đã chạy thử ngày 07/12/2026 trên máy cgroup v1: trong container
  `--privileged --cgroupns=private`, `check` qua (1,1 s, 213 MB) và 20/20 bài test qua;
  ngày 08/12/2026 với engine thật: `check` qua và 26/26 bài test qua.
  CI job `docker` dựng đúng `worker/Dockerfile` (`--target worker` và `--target test`) và
  chạy lại trên runner cgroup v2, nơi `bootstrap_cgroup_v2()` được kiểm chứng lần đầu.
  Lưu ý: jail gắn `/etc/alternatives` của container vào trong, vì `g++` và `python3` của
  Ubuntu trỏ qua đó; ảnh tự dựng thiếu thư mục này sẽ báo `No such file or directory: 'g++'`.
- **cgroup v2 ngoài Docker** đã được CI job `test` kiểm chứng (20/20 qua trên ubuntu-24.04).
- Worker cần `--privileged` (giống Judge0 chạy isolate). Vì vậy hãy đặt worker trên **máy
  riêng không giữ bí mật**, và chỉ cho nó nói chuyện với hàng đợi.
- seccomp đang là danh sách chặn (denylist). Có thể siết thành danh sách cho phép sau khi
  ghi lại các syscall mà g++ và gdb thực sự dùng.
- `RLIMIT_NPROC` tính theo uid trên toàn máy. Nếu chạy nhiều job song song mà không có
  cgroup, hãy cho mỗi slot worker một uid riêng (tham số `uid=`).
- Biên dịch `bits/stdc++.h` chiếm khoảng 1 giây trên mỗi lượt. Có thể dùng precompiled
  header làm sẵn trong image để giảm.
