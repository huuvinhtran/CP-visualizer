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
    agent.py        worker agent: nhận việc từ API qua HTTPS (bước 4)
    __main__.py     CLI: check / trace / cleanup / agent
  smoke_engine/     engine tối giản, chỉ dùng trong vài bài test sandbox
  tests/
    hostile/        14 chương trình phá hoại + 1 bài hợp lệ (đệ quy sâu)
    test_sandbox.py 32 bài test (9 bài chạy engine thật trong jail)
    test_agent.py   10 bài cho agent với API giả (không cần root)
    test_jail_python.py 3 bài: chọn trình thông dịch dựng jail (không cần root)
    stress/         3 bộ kiểm tra chạy tay (~7 phút): code kiểu thi, phá hoại dưới gdb,
                    chạy song song / worker bị giết
../worker/Dockerfile  image worker (Ubuntu 24.04 + g++ + gdb + libseccomp2)
```

## Chạy thử

Cần Linux, quyền root, `g++`, `gdb`, `python3` ≥ 3.12, `libseccomp2`.

```bash
cd sandbox
sudo python3 -m pytest tests -v                 # 32 bài test, khoảng 50–60 giây
sudo python3 -m cpviz_sandbox check             # tự kiểm tra nhanh
sudo python3 -m cpviz_sandbox cleanup           # dọn cgroup/thư mục job sót lại sau sự cố
sudo python3 -m cpviz_sandbox trace /đường/dẫn/main.cpp --input /đường/dẫn/input.txt

# Kiểm tra toàn diện (chạy tay, nên chạy lại trên máy production trước beta):
sudo python3 tests/stress/cp_cases.py           # 42 ca code kiểu thi, ~2 phút
sudo python3 tests/stress/hostile_cases.py      # 26 ca phá hoại dưới gdb, ~2 phút
sudo python3 tests/stress/concurrency_cases.py  # song song, 40 lượt liền, worker bị giết, ~3 phút
```

Trong code:

```python
from cpviz_sandbox import cleanup_stale
from cpviz_sandbox.job import normalize_newlines, run_trace_job

cleanup_stale()                         # khi worker khởi động (và định kỳ): an toàn khi đang có job
r = run_trace_job(code, stdin)          # {"status", "trace", "program_stdout", "sandbox", ...}
```

`status` của job:

| status | Nghĩa | Có trace? |
|---|---|---|
| `ok` | Có trace hợp lệ. Kết quả của chương trình nằm ở `trace["status"]`: `finished`, `compile_error`, `runtime_error` (kể cả vượt giới hạn output: SIGXFSZ), `timeout`, `step_limit`, `tracer_error` | có |
| `memory_limit` | cgroup OOM-kill (chương trình dùng quá 1 GiB) | có thể có trace một phần |
| `rejected` | Chưa chạy: code/input quá 64 KiB, không phải chuỗi, hoặc chứa ký tự Unicode hỏng (`\ud800`); xem `reason` | không |
| `invalid_trace` | Trace không qua `validate_trace` (bị làm giả hoặc hỏng) | không |
| `timeout`, `cpu_limit`, `output_limit`, `runtime_error` | Cả jail bị dừng trước khi engine ghi được trace | không |
| `engine_error`, `sandbox_error` | Lỗi phía hệ thống | không |

`run_trace_job` đổi CRLF và CR đơn lẻ thành LF trước khi chạy (engine và g++ đều hiểu xuống
dòng như vậy). **API phải gọi `normalize_newlines` trên code và input trước khi lưu và trước
khi tự kiểm tra lại trace**, nếu không trace của code dán từ Windows sẽ bị coi là giả.

## Worker agent (bước 4)

```bash
sudo CPVIZ_API_URL=https://api.<tên miền> CPVIZ_WORKER_TOKEN=cpvw_... python3 -m cpviz_sandbox agent
# Docker: docker run -d --privileged --cgroupns=private --stop-timeout 45 \
#             -e CPVIZ_API_URL=... -e CPVIZ_WORKER_TOKEN=... cpviz-worker agent
```

Agent chạy ngoài jail, chỉ dùng thư viện chuẩn, chỉ nói chuyện với API qua HTTPS (không theo
redirect, `http://` bị từ chối trừ khi `CPVIZ_ALLOW_HTTP=1`). Vòng lặp mỗi slot: long-poll
`POST /internal/v1/lease` kèm dấu vân tay engine → `run_trace_job(code, stdin,
extra_args=["--std", std], uid=60000 + slot)` → heartbeat mỗi 15 giây trong lúc chạy → gửi
phong bì gzip `PUT /internal/v1/jobs/{id}/result`. Chuẩn C++ được kiểm tra lại theo danh sách
cho phép trước khi đưa vào cờ `-std=`. `cleanup_stale()` khi khởi động và mỗi 10 phút. SIGTERM:
ngừng nhận việc, chạy nốt việc đang dở rồi thoát. Biến môi trường: đầu file `agent.py`.

Máy worker chỉ giữ token worker (tạo bằng `python -m cpviz_api worker-token create <tên>` trên
máy API, thu hồi được); không có khoá DB, Valkey hay API AI.

## Các lớp bảo vệ

| Lớp | Chặn được gì |
|---|---|
| PID namespace + pid 1 riêng | Không thấy và không đụng được tiến trình máy chủ; pid 1 thoát là mọi tiến trình con chết theo |
| Network namespace | Không ra mạng ngoài, không gọi được Redis/DB nội bộ, không có DNS |
| Mount namespace + chroot | Chỉ thấy `/usr` (chỉ đọc), `/etc` tối thiểu, `/dev` vô hại, `/box` và `/tmp` là tmpfs giới hạn dung lượng và số file (`nr_inodes`, mặc định 4096) |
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

## Kiểm tra toàn diện ngày 09/12/2026

Chạy trên máy cgroup v1 (Linux 6.18, 2 vCPU, 8 GB), qua đúng đường `run_trace_job` (code
chạy dưới gdb như production). Ba bộ kiểm tra nằm ở `tests/stress/`.

- **42 ca code kiểu thi:** 11 bài mẫu, `freopen("BAI.INP")`, `#define int long long`,
  `#pragma GCC optimize/target`, `long long` 10^18 (ghi dạng chuỗi), mảng toàn cục 10^6,
  `while (cin >> x)`, scanf/printf, map/set/vector 2D, lambda, comment tiếng Việt, CRLF,
  input rỗng, `__int128`, lỗi dịch, chia 0, truy cập con trỏ rỗng, assert, vòng lặp vô hạn,
  quá 3.000 bước, đệ quy 10^5 tầng, đúng/vượt 64 KiB code và input. Output so với chạy thẳng.
- **26 ca phá hoại dưới gdb:** `#include` chính nó, hàng nghìn lỗi dịch qua macro, template
  lồng sâu, constexpr chạy lâu, `#include "/etc/shadow"`, fork bomb, 10.000 thread, xin 3 GB,
  ăn RAM dần, in vô hạn, làm đầy `/box`, hết inode, `kill(-1)`, giết gdb, sleep mãi, tiến
  trình nền sống sót, ghi đè `trace.json` liên tục, symlink `trace.json` → `/etc/passwd`,
  ptrace tracer, ghi vào `/engine`, mạng/DNS, con trỏ vòng, map 10^5, vector 2000×2000,
  trace lớn, DFS 10^4 tầng. Sau mỗi ca: không còn tiến trình uid 65534, cgroup, mount hay
  thư mục job nào.
- **Song song và sự cố:** 3 và 6 lượt cùng lúc đều đúng (~80 lượt/phút trên 2 vCPU); lượt hợp
  lệ vẫn đúng khi chạy cạnh 4 lượt phá hoại; 40 lượt liền không rò fd; worker hoặc outer bị
  SIGKILL giữa chừng thì jail chết theo, phần sót được `cleanup_stale()` dọn.

Lỗi tìm ra và đã sửa (mỗi lỗi một commit kèm test):

| Lỗi | Trước | Sau |
|---|---|---|
| Code/input có CRLF hoặc CR đơn lẻ | `invalid_trace` | chuẩn hoá về LF, trace giống hệt bản LF |
| Chuỗi chứa `\ud800` (JSON cho phép) | `run_trace_job` ném `UnicodeEncodeError` | `rejected` |
| Chương trình xin 3 GB RAM | `ok` + trace `finished`, output rỗng | `memory_limit` + trace `runtime_error` tại đúng dòng |
| In vô hạn ra stdout | `/tmp` đầy trước, `tracer_error` | SIGXFSZ ở 20 MiB, `runtime_error` "vượt giới hạn output" |
| Vòng lặp ngay đầu `main` sau bước cuối | breakpoint `main` sót lại, chạy chậm tới hết 10 s | chạy tốc độ thật (engine) |
| Tạo hàng triệu file rỗng | ăn ~1 GB RAM của jail | ENOSPC ở ~4.095 file, ~9 MB |
| Worker/outer bị SIGKILL | sót cgroup và thư mục job | `cleanup_stale()` |

Docker không chạy được trên máy này (registry bị chặn); CI job `docker` kiểm tra lại trong
container `--privileged` trên cgroup v2.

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
- Tiến trình dựng jail chạy bằng Python có stdlib nằm dưới `/usr` (jail chỉ gắn `/usr` của
  host): nếu `sys.executable` có stdlib ở chỗ khác (vd. `/opt/hostedtoolcache` của
  actions/setup-python) thì dùng `/usr/bin/python3`, hoặc đặt `CPVIZ_JAIL_PYTHON`. Lỗi từng
  gặp trên CI với Python 3.14: "No module named 'warnings'" sau chroot.
- seccomp đang là danh sách chặn (denylist). Có thể siết thành danh sách cho phép sau khi
  ghi lại các syscall mà g++ và gdb thực sự dùng.
- `RLIMIT_NPROC` tính theo uid trên toàn máy. Nếu chạy nhiều job song song mà không có
  cgroup, hãy cho mỗi slot worker một uid riêng (tham số `uid=`).
- Chương trình và tracer dùng chung uid và chung `/tmp`, nên code cố ý làm đầy `/tmp` hoặc ghi
  đè file của tracer làm lượt của chính nó ra `tracer_error`/`invalid_trace`. Không ảnh hưởng
  lượt khác hay máy chủ; chấp nhận cho MVP.
- Tiến trình nền (fork rồi không thoát) giữ pipe của gdb nên lượt kéo dài tới ~23 giây dù
  `main` đã xong; vẫn trong hạn 30 giây.
- Mỗi jail tối đa 64 tiến trình/luồng (cgroup `pids`), gồm cả g++, gdb và tracer: chương
  trình chỉ tạo được khoảng 15 thread. Đủ cho CP.
- Đệ quy sâu (DFS 10^4 tầng) mất ~10 giây cho ~2.400 bước, vì mỗi bước ghi tới 40 frame;
  tối ưu thuộc engine.
- Biên dịch `bits/stdc++.h` chiếm khoảng 1 giây trên mỗi lượt. Có thể dùng precompiled
  header làm sẵn trong image để giảm.
