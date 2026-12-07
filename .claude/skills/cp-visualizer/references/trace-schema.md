# Định dạng trace JSON (trace_cpp.py)

```jsonc
{
  "source_path": "solution.cpp",
  "code": "…toàn bộ mã nguồn…",
  "input": "…stdin đã dùng…",
  "status": "finished | step_limit | runtime_error | compile_error | timeout | tracer_error",
  "error": null,                  // thông báo lỗi (biên dịch / runtime / tracer)
  "stdout": "…toàn bộ output…",
  "steps": [
    {
      "step": 0,                  // số thứ tự bước (0-based)
      "line": 24,                 // dòng SẮP chạy (1-based) trong file người dùng
      "func": "main",             // hàm trong cùng
      "depth": 1,                 // số frame thuộc code người dùng (đệ quy → tăng)
      "stack": [                  // ngoài cùng → trong cùng
        {
          "func": "build",
          "line": 12,
          "locals": {
            "id":  {"type": "int", "value": 2, "kind": "scalar", "arg": true},
            "v":   {"type": "std::vector<int>", "value": [1, 2], "kind": "vector",
                    "size": 2, "truncated": false, "summary": "std::vector of length 2, capacity 2"},
            "m":   {"type": "std::map<int,int>", "value": [[1, 2]], "kind": "map", "size": 1}
          }
        }
      ],
      "globals": {
        "tree": {"type": "long long [400020]", "value": [0, 14, 8, 6], "kind": "array",
                 "size": 400020, "used": 10, "truncated": true}
      },
      "changed": ["g:tree", "2:build:id"],   // biến đổi giá trị so với bước trước
                                             //   "g:<tên>" = toàn cục, "<i>:<hàm>:<tên>" = local frame i
      "stdout_len": 5,            // số ký tự stdout đã in tới bước này
      "error": "…"                // chỉ có ở bước crash
    }
  ]
}
```

## Quy ước giá trị

| `kind` | `value` |
|---|---|
| `scalar` | số / bool; `char` in được → chuỗi 1 ký tự |
| `string` | chuỗi |
| `array` | list (mảng C); mảng toàn cục cắt tới `used` = sau phần tử khác 0 cuối cùng |
| `vector`, `deque`, `set`, `list`, `queue`, `stack`, `priority_queue`, `bitset` | list theo thứ tự pretty-printer của libstdc++ (priority_queue: thứ tự heap nội bộ) |
| `map` | list các cặp `[key, value]` |
| `struct` | object `{trường: giá trị}` (pair → `{first, second}` hoặc `[a, b]`) |
| `pointer` | chuỗi hex hoặc `null` |
| `uninitialized` / `error` | `"?"` — chưa khởi tạo hoặc không đọc được |

Giới hạn mặc định: 64 phần tử mỗi mảng/container cấp ngoài, 16 phần tử cấp lồng,
độ sâu lồng 3, tối đa 40 frame, 3000 bước.
