---
name: cp-visualizer
description: Trực quan hoá từng bước code C++ kiểu competitive programming và chỉ ra kiến thức, kỹ thuật được dùng (segment tree, DSU, Dijkstra, DP...). Dùng khi người dùng gửi code C++ hoặc lời giải bài CP và muốn xem code chạy thế nào, debug, hay hỏi code dùng thuật toán gì.
---

# CP Visualizer

Biến một lời giải C++ thành: (1) trace từng bước chạy thật, (2) danh sách kỹ thuật CP
được dùng kèm mức độ L1–L5 và độ phức tạp, (3) trang HTML tự chứa để tua tiến/lùi,
có hình vẽ theo ngữ nghĩa (segment tree thành cây, DSU thành rừng, Fenwick kèm đoạn
phụ trách) và chế độ "đoán dòng tiếp theo".

Nguyên tắc cốt lõi: **trace là nguồn sự thật**. Giá trị biến, thứ tự dòng, output phải
lấy từ trace JSON, không bao giờ tự suy đoán. LLM chỉ dùng để chọn bước đáng chú ý
và giải thích.

## Quy trình

1. **Chuẩn bị file.** Lưu code vào `solution.cpp`. Nếu code đọc stdin (`cin`, `scanf`)
   thì cần input: dùng input người dùng đưa, hoặc test mẫu của đề; nếu không có, tự tạo
   một test **nhỏ** (vài phần tử) và nói rõ là test tự tạo. Test nhỏ giúp trace ngắn, dễ xem.

2. **Kiểm tra công cụ.** `which g++ gdb`. Cả hai có → bước 3. Thiếu → bỏ qua trace,
   chỉ chạy bước 4 và giải thích tĩnh; nói rõ cho người dùng là chưa chạy thật được.

3. **Chạy trọn gói** (đường dẫn tính từ thư mục skill này):
   ```bash
   python3 scripts/cpviz.py solution.cpp --input input.txt --html viewer.html --json result.json
   ```
   - `status=finished`: tốt.
   - `step_limit`: test quá lớn → giảm input hoặc `--max-steps 6000`.
   - `runtime_error`: báo dòng lỗi (có trong `error`, `stopped_line` và bước cuối của trace).
   - `timeout`: chạy quá giới hạn thời gian (mặc định 10 s): vẫn có trace một phần;
     `stopped_line` thường là vòng lặp không dừng, `line_counts` cho biết dòng chạy nhiều nhất.
   - `compile_error`: đưa lỗi biên dịch cho người dùng, gợi ý sửa.
   Mỗi lần chạy mất khoảng 1–3 giây với test nhỏ.

4. **Nhận diện riêng** (khi không trace được, hoặc muốn xem chi tiết):
   ```bash
   python3 scripts/cpviz.py solution.cpp --detect-only
   ```

5. **Giao kết quả.** Đưa `viewer.html` cho người dùng (publish thành artifact nếu có công cụ
   artifact, nếu không thì gửi file). Đây là sản phẩm chính.

6. **Giải thích (tiếng Việt).** Đọc `result.json` rồi viết:
   - Mỗi kỹ thuật chính (`primary: true`): là gì, nằm ở dòng nào (`evidence`), mức L1–L5,
     độ phức tạp (`complexity.by_technique`), bài tham khảo (`reference`). Tra
     `references/cp-knowledge-base.md` để lấy mô tả và kỹ thuật liên quan nên học tiếp.
   - 2–4 "khoảnh khắc đáng chú ý" trong trace, trích **số bước** để người dùng tua tới:
     lần đầu cấu trúc dữ liệu được dựng xong, một lần nén đường DSU, một lần relax cạnh,
     điểm đệ quy sâu nhất (`depth` lớn nhất)… Tìm bằng các trường `changed`, `depth`, `line`.
   - Nếu có lỗi: chỉ ra bước/dòng gây lỗi và giá trị biến tại đó.
   Không liệt kê lại toàn bộ trace.

## Đọc trace

Cấu trúc JSON xem `references/trace-schema.md`. Nhanh:
`steps[i] = {step, line, func, depth, stack[{func, line, locals}], globals, changed, stdout_len}`.
Mảng toàn cục được cắt đuôi toàn 0, tối đa 64 phần tử mỗi mảng. `notes` cho biết engine đã
chỉnh gì trong code (tắt `#pragma GCC optimize`, bỏ qua `freopen`); `exit_code` khác 0 nghĩa
là judge sẽ tính lỗi khi chạy.

## Giới hạn hiện tại (nói thật với người dùng khi gặp)

- Chỉ C++ một file, chạy với g++ `-std=c++17 -O0`.
- Một dòng chứa nhiều câu lệnh được tính là một bước; vòng lặp viết trên một dòng chạy
  tốc độ thật và thường chỉ là một bước.
- Biến chưa khởi tạo hiển thị giá trị rác trong bộ nhớ.
- Container rất lớn chỉ hiện 64 phần tử đầu.
- Nhận diện là heuristic (regex có trọng số): có thể sót kỹ thuật lạ hoặc viết kiểu khác thường.
  Khi không chắc, đọc code và tự đánh giá thêm, nói rõ phần nào là suy luận.

## An toàn

Code được **chạy thật**. Chỉ chạy trong sandbox/container dùng một lần. Không chạy code
có dấu hiệu đọc/ghi file hệ thống, mạng, hay `system()` mà không hỏi người dùng.
Khi đưa lên server: chạy trong sandbox như isolate/Judge0, giới hạn CPU, RAM, thời gian.

## Mở rộng

- Thêm luật nhận diện: sửa `RULES` trong `engine/cpviz_engine/detect_techniques.py` của repo
  (trong gói .skill: `scripts/cpviz_engine/detect_techniques.py`) (id, tên, nhóm, mức,
  ngưỡng, các regex có trọng số), thêm độ phức tạp vào `KNOWN_COMPLEXITY`, rồi chạy
  `python3 tests/test_cpviz.py` ở gốc repo (nếu có) để chắc không hỏng luật cũ.
- Thêm hình vẽ ngữ nghĩa: `semantic_hints()` trong `scripts/build_viewer.py` tìm tên mảng,
  `renderSemantic()` trong template vẽ.
