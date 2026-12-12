---
description: Trực quan hoá một file C++ và giải thích kỹ thuật được dùng
argument-hint: <file.cpp> [file-input]
---

Dùng skill cp-visualizer cho: $ARGUMENTS

1. Tách đối số: file nguồn là đối số đầu, file input (nếu có) là đối số thứ hai.
   Nếu code đọc stdin mà không có file input, tạo một test nhỏ hợp lệ và báo đó là test tự tạo.
2. Chạy:
   `python3 .claude/skills/cp-visualizer/scripts/cpviz.py <file> --input <input> --html out/<tên>.html --json out/<tên>.json`
3. Báo cho tôi bằng tiếng Việt: trạng thái chạy, các kỹ thuật chính (mức L1–L5, dòng code,
   độ phức tạp), 2–4 bước đáng chú ý trong trace (kèm số bước), và đường dẫn file HTML.
   Mọi giá trị biến phải lấy từ file JSON, không đoán.
