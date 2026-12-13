# Định dạng trace JSON, phiên bản 1 (engine/cpviz_engine/trace_cpp.py)

Schema chính thức: `engine/cpviz_engine/schema/trace-v1.schema.json` (JSON Schema 2020-12).
Kiểm tra: `cpviz_engine.schema.validate_trace(trace, code, stdin)`.

```jsonc
{
  "version": 1,
  "source_path": "solution.cpp",
  "code": "…toàn bộ mã nguồn gốc…",
  "input": "…stdin đã dùng…",
  "status": "finished | step_limit | timeout | runtime_error | compile_error | tracer_error",
  "error": null,                  // thông báo tiếng Việt (biên dịch / runtime / quá thời gian)
  "exit_code": 0,                 // mã thoát của main; khác 0 = judge tính là lỗi khi chạy;
                                  // null + runtime_error = bị tín hiệu giết (vd. SIGKILL khi tràn bộ nhớ)
  "stopped_line": null,           // timeout / runtime_error: dòng đang chạy khi dừng
  "stdout": "…output…",           // giữ tối đa 64 KiB
  "stdout_truncated": false,
  "notes": ["freopen được bỏ qua: …"],   // những gì engine đã chỉnh trong code trước khi chạy
  "line_counts": {"12": 340},     // số bước ghi được ở mỗi dòng (tìm vòng lặp nóng)
  "elapsed_s": 0.84,
  "limits": {"max_steps": 3000, "time_limit_s": 10, "max_elems": 64, "max_value_chars": 200},
  "steps": [
    {
      "step": 0,                  // số thứ tự bước (0-based, liên tục)
      "line": 24,                 // dòng SẮP chạy (1-based) trong file người dùng
      "func": "main",             // hàm trong cùng
      "depth": 1,                 // số frame của code người dùng đang sống (đệ quy → tăng)
      "stack": [                  // ngoài cùng → trong cùng, tối đa 40 frame trong cùng
        {
          "func": "build",
          "line": 12,
          "locals": {
            "id":  {"type": "int", "value": 2, "kind": "scalar", "arg": true},
            "v":   {"type": "std::vector<int>", "value": [1, 2], "kind": "vector",
                    "size": 2, "truncated": false, "summary": "std::vector of length 2"},
            "m":   {"type": "std::map<int,int>", "value": [[1, 2]], "kind": "map", "size": 1}
          }
        }
        // frame ở giữa stack sâu: {"func", "line", "locals": {}, "locals_elided": true}
      ],
      "stack_truncated": true,    // chỉ có khi stack dài hơn 40 frame
      "globals": {
        "tree": {"type": "long long [400020]", "value": [0, 14, 8, 6], "kind": "array",
                 "size": 400020, "truncated": true}
      },
      "changed": ["g:tree", "2:build:id"],   // biến đổi giá trị so với bước trước
                                             //   "g:<tên>" = toàn cục, "<i>:<hàm>:<tên>" = local frame i
      "stdout_len": 5,            // số byte stdout đã in tới bước này
      "error": "…"                // chỉ có ở bước crash / bước dừng vì quá thời gian
    }
  ]
}
```

## Bước là gì

Tracer đặt breakpoint ở mọi địa chỉ trong line table của file người dùng. Một bước được ghi
khi chương trình đổi frame, đổi dòng, hoặc nhảy lùi trong cùng một dòng. Vì vậy:
- nhiều câu lệnh trên một dòng = một bước;
- vòng lặp viết trên một dòng (`for (...) s += a[i];`) chạy tốc độ thật, thường là một bước;
- vào hàm (kể cả đệ quy) luôn là bước mới, ở dòng khai báo hàm hoặc dòng đầu thân hàm.
- `locals` chỉ có biến đã khai báo tới dòng hiện tại. Biến khai báo ngay ở dòng sắp chạy
  (`for (int i = 0; ...)`, `int x = f();`) chỉ xuất hiện khi chương trình đã qua dòng đó trong
  lần gọi hàm này, vì trước đó giá trị là rác của stack.

## Quy ước giá trị

| `kind` | `value` |
|---|---|
| `scalar` | số / bool; `char` in được → chuỗi 1 ký tự; số nguyên ngoài ±(2^53 − 1) → chuỗi thập phân (xem dưới) |
| `string` | chuỗi (cắt ở 200 ký tự, thêm `…`); cả mảng `char[]` (tới ký tự NUL đầu tiên) |
| `array` | list (mảng C); mảng toàn cục cắt đuôi toàn 0. Mảng lớn: chỉ đọc 4096 phần tử đầu; `used` chỉ có khi đã đọc hết mảng |
| `vector`, `deque`, `set`, `list`, `queue`, `stack`, `priority_queue`, `bitset` | list theo thứ tự pretty-printer của libstdc++ (priority_queue: thứ tự heap nội bộ) |
| `map` | list các cặp `[key, value]` |
| `struct` | object `{trường: giá trị}` |
| `pointer` | chuỗi hex hoặc `null`. Biến con trỏ (không nằm trong mảng/struct) trỏ tới số, `char` hay struct có thêm `target`: giá trị được trỏ tới, một tầng |
| `uninitialized` / `error` | `"?"`: chưa khởi tạo hoặc không đọc được |
| `opaque` / `other` | chuỗi mô tả |

**Số nguyên lớn:** JavaScript (`JSON.parse` ở trình duyệt) làm tròn số nguyên vượt
2^53 − 1, nên mọi số nguyên ngoài ±(2^53 − 1) (long long cỡ 10^18, hash, `unsigned long long`)
được ghi dạng chuỗi thập phân, ví dụ `"1000000000000000007"`, ở biến đơn lẫn trong mảng/vector.
Frontend hiển thị chuỗi đó nguyên văn; muốn tính toán thì dùng `BigInt`.

Giới hạn mặc định: 3000 bước, 10 giây chạy, 64 phần tử mỗi mảng/container cấp ngoài,
16 phần tử cấp lồng, độ sâu lồng 3, 40 frame (biến cục bộ của 8 frame trong cùng + frame
ngoài cùng), trace tối đa 12 MB (đầy thì dừng ghi như hết bước).

## An toàn

Trace do code chạy trong sandbox sinh ra: luôn kiểm tra bằng `validate_trace` trước khi
dùng, dùng bản code/input của chính mình thay cho bản trong trace, và chỉ hiển thị giá
trị bằng `textContent`.
