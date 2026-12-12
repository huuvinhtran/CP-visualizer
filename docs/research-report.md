# Nghiên cứu sâu: xây dựng Competitive Programming Visualizer

> Tổng hợp 05/12/2026. Bổ sung cho `cp-knowledge-base.md` (kiến thức CP) và
> `visualizer-landscape.md` (khảo sát đối thủ). Tài liệu này trả lời: **làm thế nào** để
> chạy code, hiểu code bằng AI/ML, sinh visualization đúng, và dạy hiệu quả.

## 1. Kết luận chính

1. **Chạy thật để lấy trace, AI chỉ diễn giải.** Để LLM tự mô phỏng thuật toán rồi dựng
   hình gây ảo giác; ALGOGEN tách hai phần này và nâng tỉ lệ thành công từ 82,5% lên 99,8%.
   LLM khi đoán trace hay thêm/bớt thay đổi biến trong vòng lặp.
2. **gdb + Python API đủ để trace C++ kiểu CP ngay hôm nay** — đã có prototype chạy được
   (mục 7), xử lý STL nhờ pretty-printer của libstdc++, ~1,5–2 giây mỗi bài mẫu.
3. **Nhận diện kỹ thuật nên lai: luật tĩnh → LLM xác nhận → model huấn luyện.** Static
   analysis + LLM cho F1 75–77% và giảm 72–97% số lần gọi LLM; bài toán đa nhãn trên code
   thật vẫn khó (model đồ thị tốt nhất trên ALG-109 chỉ đạt micro-F1 ~65%).
4. **Hình vẽ theo ngữ nghĩa là điểm khác biệt**: ánh xạ mảng/biến sang cấu trúc thuật toán
   (cây, rừng, đồ thị, bảng DP) — chưa công cụ phổ biến nào làm từ code người dùng.
5. **Tương tác chủ động quan trọng hơn hình đẹp.** Trace hoạt hình do AI sinh chỉ giúp
   ngắn hạn; cần cá nhân hoá, dùng lặp lại, và buộc người học dự đoán.

## 2. Tầng thực thi & trace

| Cách | Ưu | Nhược | Dùng khi |
|---|---|---|---|
| **gdb + Python API** (đang dùng) | Chính xác, đọc được STL qua pretty-printer, không sửa code | Chậm nếu nhiều bước; cần server | MVP |
| Valgrind (cách của Python Tutor C/C++) | Duyệt bộ nhớ an toàn, phát hiện lỗi bộ nhớ chính xác hơn gdb/printf | Chậm, phức tạp | Chế độ "tìm lỗi bộ nhớ" |
| rr (record/replay) | Ghi một lần, tua ngược thật, tất định | Chỉ Linux x86, cần quyền perf | Debug nâng cao |
| Clang → WebAssembly trong trình duyệt | Không cần server, offline; DevTools debug được C++ qua DWARF | Lần tải đầu ~60–100 MB; trace phải tự instrument | v2 |
| Instrument mã nguồn (tree-sitter/Clang chèn lệnh ghi) | Nhanh với test lớn | Khó đúng với mọi cú pháp C++ | Khi cần trace test lớn |

**Sandbox bắt buộc** khi chạy code người dùng trên server: Judge0 (mã nguồn mở, dùng
`isolate` — sandbox từng dùng ở IOI) hoặc container dùng một lần, không mạng, giới hạn
CPU/RAM/thời gian/số tiến trình.

**Vượt giới hạn ~1.000 bước của Python Tutor:** ghi trace đầy đủ (hiện 3.000 bước, có thể
tăng), rồi để AI chọn *keyframe* (bước cấu trúc dữ liệu đổi, đệ quy sâu nhất, lỗi) và
cho người dùng nhảy tới.

## 3. Tầng hiểu code: ML/DL nhận diện kỹ thuật

**Dữ liệu sẵn có**

| Dataset | Quy mô | Ghi chú |
|---|---|---|
| Project CodeNet (IBM) | ~14 triệu lời giải, 4.000 bài | Nhãn là *bài*, không phải *kỹ thuật*; có benchmark C++1000/C++1400 |
| POJ-104 | 52.000 chương trình, 104 bài | Đã bão hoà (~95–98% accuracy) — không phân biệt được model |
| ALG-109 (MVG) | 11.913 chương trình, 109 thuật toán/CTDL, đa nhãn (~1,94 nhãn/bài) | Sát nhất với nhu cầu app; công khai tại `githubg0/mvg` |
| COFO | 369K lời giải, 809 bài Codeforces, có tag | Tag là của *đề*, không phải của *lời giải* |
| AMT / tag prediction | Đề Codeforces + tag + độ khó | Dự đoán từ đề, không từ code |

**Phương pháp**
- Model đồ thị đa góc nhìn (MVG: data-flow, control-flow, read-write) trên ALG-109:
  micro-F1 65,26%, exact match 36,27% — tốt nhất trong các baseline, nhưng còn xa hoàn hảo.
- Kết hợp text đề + code tốt hơn từng nguồn riêng (PR-AUC +0,175 so với chỉ dùng code).
- LLM + static analysis: F1 tăng tới 12 điểm phần trăm so với LLM đơn thuần, giảm mạnh số
  lần gọi; LLM vẫn nhận ra phần lớn thuật toán kể cả khi tên biến bị làm rối.

**Đề xuất cho app (3 tầng)**
1. *Luật tĩnh* (đã có: 91 luật, có bằng chứng dòng code, mức L1–L5) — nhanh, giải thích được.
2. *LLM xác nhận + giải thích*: đưa code + kết quả luật + trace tóm tắt, yêu cầu xác nhận
   từng nhãn và bổ sung nhãn thiếu; LLM chỉ được trích dòng code có thật.
3. *Model huấn luyện* (v2): gán nhãn lời giải Codeforces/CSES theo taxonomy của
   `cp-knowledge-base.md` (dùng tầng 1+2 để gán nhãn sơ bộ, người duyệt), fine-tune
   UniXcoder/GraphCodeBERT hoặc model đồ thị; đánh giá bằng micro-F1 đa nhãn.

## 4. Tầng sinh visualization

- Trace JSON (đúng tuyệt đối) → *bộ ánh xạ ngữ nghĩa* → template hình vẽ theo kỹ thuật.
  Bộ ánh xạ có thể là luật (prototype: tìm mảng `[4*N]` → segment tree, `p[x]=find(p[x])` →
  DSU, `i += i & -i` → Fenwick) hoặc LLM chọn template + chỉ ra biến nào là gì.
- Template cần làm tiếp: đồ thị từ adjacency list (tô màu theo BFS/DFS/dist), bảng DP có
  mũi tên phụ thuộc, cây đệ quy → DAG khi memo, deque/stack đơn điệu, hai con trỏ trên mảng.
- Video (Manim) chỉ là tính năng xuất phụ; nếu làm, dùng kiến trúc kiểu ALGOGEN
  (trace → ngôn ngữ style → renderer tất định), không để LLM viết thẳng code Manim.

## 5. Sư phạm

- Meta-study 24 thí nghiệm (Hundhausen et al. 2002): cách người học *dùng* visualization
  quan trọng hơn *nội dung* hình. Engagement taxonomy (Naps et al. 2002): không xem → xem →
  trả lời → thay đổi → xây dựng → trình bày.
- Trace hoạt hình do AI sinh (TU Delft + UofT, ~1.100 sinh viên, 2026): cải thiện kết quả
  tức thời ở chủ đề vòng lặp, **không** cải thiện điểm thi; nhóm tương tác trung bình làm kém
  hơn chút so với đọc text → cá nhân hoá, tránh lớp hình thừa, dùng lặp lại.
- Giải thích do LLM sinh từng chỉ đúng ~67% (nghiên cứu năm 2022 với model đời cũ) → luôn
  neo giải thích vào trace thật và dòng code cụ thể.
- Áp dụng: chế độ "đoán dòng tiếp theo" (đã có), mở rộng sang đoán giá trị biến/nút thăm
  tiếp; quiz sinh từ chính code người dùng; lộ trình học theo L1–L5.

## 6. Kiến trúc đề xuất

```
 Trình duyệt (editor Monaco + viewer)
        │  code + stdin
        ▼
 API ──► Hàng đợi ──► Worker trong sandbox (isolate/container, không mạng)
                         ├─ g++ -g -O0
                         └─ gdb + gdb_tracer.py ──► trace.json (nguồn sự thật)
        ▼
 Bộ nhận diện: luật tĩnh ──► LLM xác nhận/giải thích ──► (v2) model huấn luyện
        ▼
 Bộ ánh xạ ngữ nghĩa: biến → cấu trúc (cây/rừng/đồ thị/bảng DP) + chọn keyframe
        ▼
 Viewer: tua bước, hình ngữ nghĩa, đoán bước tiếp theo, giải thích tiếng Việt,
         liên kết bài học (cp-algorithms / USACO Guide / VNOI / CSES)
```

**Lộ trình:** MVP (viewer hiện tại + backend sandbox + LLM giải thích) → v1 (thêm template
ngữ nghĩa, keyframe, quiz) → v2 (model nhận diện riêng, C++ chạy bằng WebAssembly).

## 7. Prototype đã dựng (bộ khởi đầu `cp-visualizer`)

- `trace_cpp.py` + `gdb_tracer.py`: biên dịch, chạy dưới gdb, bước từng dòng trong file
  người dùng (bỏ qua thư viện chuẩn), ghi call stack, biến cục bộ/toàn cục, stdout theo
  từng bước; đọc mảng số bằng một lần `read_memory`; phát hiện biến chưa khởi tạo, crash
  (SIGSEGV…), lỗi biên dịch, quá giới hạn bước.
- `detect_techniques.py`: 91 luật, mở rộng `#define` kiểu CP, ẩn nhãn chung khi có nhãn cụ
  thể, độ phức tạp chuẩn cho 59 kỹ thuật.
- `build_viewer.py`: HTML tự chứa — code + dòng hiện tại, call stack, biến đổi màu, segment
  tree vẽ thành cây, DSU thành rừng, Fenwick kèm đoạn phụ trách, chế độ đoán dòng.
- Test hồi quy: 11 bài nhận diện + 4 bài trace, tất cả qua.

**Hạn chế đã biết:** một dòng nhiều lệnh = một bước; biến chưa khởi tạo hiện giá trị rác;
luật regex có thể sót cách viết lạ; chưa có template đồ thị/bảng DP; chưa sandbox.

## 8. Nguồn chính

- ALGOGEN — arXiv 2605.12159; Augmented Algorithm — arXiv 2611.35634
- Neumüller et al., *Combining Static Code Analysis and LLMs…* — arXiv 2604.03048
- Long et al., *Multi-View Graph Representation… Algorithm Detection* (MVG, ALG-109) — arXiv 2202.12481
- IBM Project CodeNet — github.com/IBM/Project_CodeNet; COFO — arXiv 2503.18251
- *Predicting Tags For Programming Tasks by Combining Textual And Source Code Data* — arXiv 2301.04597
- Noviello et al., *AI-Generated Traces for Novice Programmers* — arXiv 2606.03288
- Hundhausen, Douglas & Stasko (2002); Naps et al. (2002, ITiCSE WG)
- Python Tutor C/C++ (Valgrind) — pythontutor.com/articles/c-cpp-visualizer.html
- Chrome DevTools C/C++ WebAssembly debugging; Wasmer clang-in-browser; C++ Playground (UH)
- Judge0 — github.com/judge0/judge0 (sandbox isolate)
- LLM execution traces — arXiv 2505.04441; code explanations — arXiv 2311.01490
