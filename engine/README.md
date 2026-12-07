# engine: lõi trace + nhận diện kỹ thuật (bước 2 của lộ trình)

Package `cpviz_engine`, chỉ dùng thư viện chuẩn Python (riêng kiểm tra bằng thư viện
`jsonschema` là tuỳ chọn). Dùng chung cho sandbox worker, backend API và skill của Claude.

```
cpviz_engine/
  __init__.py            trace(code, stdin), trace_file(path, stdin), detect(code)
  trace_cpp.py           biên dịch + chạy gdb; CLI là điểm vào trong sandbox
  gdb_tracer.py          chạy bên trong gdb, ghi trạng thái từng bước
  preprocess.py          chỉnh code kiểu CP trước khi biên dịch (giữ số dòng)
  detect_techniques.py   91 luật nhận diện kỹ thuật CP + độ phức tạp
  schema.py              validate_trace(): kiểm tra trace không tin cậy
  schema/trace-v1.schema.json
tests/                   pytest: ca khó của code CP, đối chiếu schema
```

## Dùng

```python
import sys; sys.path.insert(0, "engine")
from cpviz_engine import trace, detect
from cpviz_engine.schema import validate_trace

t = trace(code, stdin, time_limit_s=10, max_steps=3000)   # CHỈ chạy trong sandbox trên server
errors = validate_trace(t, code=code, stdin=stdin)          # [] nếu hợp lệ
d = detect(code)                                            # chỉ phân tích tĩnh, không chạy code
```

Trong sandbox (`sandbox/cpviz_sandbox/job.py`):
`python3 /engine/trace_cpp.py /box/main.cpp --input /box/input.txt --out /box/trace.json`
ghi `trace.json` và `program_stdout.txt`.

Định dạng trace: [`../.claude/skills/cp-visualizer/references/trace-schema.md`](../.claude/skills/cp-visualizer/references/trace-schema.md).

## Quyết định thiết kế

- **Breakpoint thay cho `step`.** `step` của gdb single-step từng lệnh máy trong một dòng:
  vòng lặp 10^5 vòng viết trên một dòng mất 50 giây, vòng lặp vô hạn làm `step` không bao
  giờ trả về. Với breakpoint ở mọi dòng của file người dùng, code chạy tốc độ thật giữa hai
  lần dừng (vòng 10^6 trên một dòng: ~1 giây).
- **Giới hạn thời gian bên trong tracer** (mặc định 10 s, nhỏ hơn 30 s của sandbox): luồng
  canh giờ gửi SIGINT, gdb dừng, người dùng nhận trace một phần kèm dòng đang chạy thay vì
  chỉ thấy "timeout". Các bước còn được ghi dần ra `steps.jsonl` phòng khi gdb bị giết.
- **Hết số bước thì chạy nốt** (xoá breakpoint) để vẫn có đủ stdout và mã thoát.
- **Mỗi bước giữ trạng thái đầy đủ** (không lưu dạng chênh lệch). Đơn giản cho frontend và
  LLM; trace lặp lại nhiều nên nén tốt: 12 MB còn 128 KB với gzip (gấp 36–95 lần trên các
  ca đo). API phải lưu và truyền trace ở dạng nén.
- **Mỗi bước rẻ bất kể độ sâu đệ quy:** độ sâu đếm bằng rbp, chỉ đọc biến cục bộ của 8 frame
  trong cùng, mảng lớn chỉ đọc 4096 phần tử đầu, `std::vector<số>` đọc thẳng bộ nhớ.
- **Code kiểu CP:** `#pragma GCC optimize/target` bị tắt; `freopen("BAI.INP", ...)` giữ
  stdin/stdout của visualizer (bài kiểu Themis/VNOI). Code người dùng thấy vẫn là bản gốc.
- **Số nguyên ngoài ±(2^53 − 1) ghi dạng chuỗi**: `JSON.parse` ở trình duyệt làm tròn chúng
  (long long 10^18, hash). Đây là ngữ nghĩa của định dạng v1, phải đúng trước khi có link chia
  sẻ đầu tiên.
- **Kiểm tra trace bằng bộ viết tay**, đối chiếu với JSON Schema trong test: `jsonschema`
  mất 17 s cho trace 12 MB, bộ viết tay 0,3 s.

## Số đo (g++ 13.3, gdb 15.1, máy 2 vCPU)

| Ca | Trước | Sau |
|---|---|---|
| Vòng lặp một dòng 10^5 vòng | 50 s | 1,1 s |
| Sàng + giai thừa 10^6 | > 60 s (timeout) | 1,0 s |
| Vòng lặp vô hạn | chỉ thấy timeout, 0 bước | timeout ở 10 s, 3000 bước, có dòng đang chạy |
| DFS đệ quy 10^5 tầng | 12 ms/bước | 2,8 ms/bước |
| Test hồi quy (11 nhận diện + 4 trace) | qua | qua |

## Hạn chế đã biết

- Chỉ x86-64 (đếm độ sâu bằng thanh ghi rbp) và libstdc++ (đọc thẳng `std::vector`).
- Trả về từ hàm không phải là một bước riêng: bước tiếp theo là dòng kế tiếp được chạy.
- `ifstream fin("BAI.INP")` chưa được chuyển sang stdin (chỉ `freopen`).
- Biến chưa khởi tạo hiện giá trị rác; container rác cỡ khổng lồ hiện `?`.
- Chưa có precompiled header: biên dịch `bits/stdc++.h` mất khoảng 1 giây mỗi lượt.

## Test

```bash
python3 -m pytest engine/tests -v      # 37 bài: ca khó + đối chiếu schema (cần g++, gdb, jsonschema)
python3 tests/test_cpviz.py --trace    # test hồi quy của bộ khởi đầu
```
