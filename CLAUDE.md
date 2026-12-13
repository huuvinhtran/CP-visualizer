# Competitive Programming Visualizer

App giúp người học hiểu code chạy thế nào: người dùng gửi code (ưu tiên C++ kiểu CP),
app chạy từng bước, vẽ trạng thái theo ngữ nghĩa thuật toán, và chỉ ra kiến thức/kỹ thuật
được áp dụng kèm mức độ và độ phức tạp.

## Quyết định kiến trúc đã chốt

1. **Trace thật là nguồn sự thật.** Giá trị biến, thứ tự dòng, output lấy từ việc chạy thật
   (gdb + Python API). AI/LLM không bao giờ "đoán" giá trị biến. Lý do: các hệ thống để LLM
   vừa mô phỏng vừa dựng hình bị ảo giác; tách thực thi khỏi dựng hình tăng tỉ lệ đúng từ
   ~82,5% lên ~99,8% (ALGOGEN, arXiv 2605.12159).
2. **AI dùng để diễn giải:** ánh xạ trace → ngữ nghĩa (mảng `tree[4n]` → cây), chọn bước
   đáng chú ý, giải thích bằng tiếng Việt, sinh câu hỏi dự đoán.
3. **Nhận diện kỹ thuật = luật tĩnh + LLM xác nhận** (sau này + model huấn luyện).
   Static analysis + LLM chính xác hơn và rẻ hơn LLM đơn thuần (arXiv 2604.03048).
4. **C++ + stdin + test cỡ CP là ưu tiên số 1** (điểm yếu lớn nhất của Python Tutor).
5. **Tương tác chủ động** (đoán bước tiếp theo, quiz từ chính code) quan trọng hơn hình đẹp
   (meta-study Hundhausen et al. 2002; engagement taxonomy Naps et al.).

## Cấu trúc repo

```
CLAUDE.md                         # file này
.mcp.json                         # MCP server cho Claude Code: context7, playwright, github
engine/cpviz_engine/              # lõi (chỉ thư viện chuẩn Python), bước 2 của lộ trình
  trace_cpp.py                    #   biên dịch + gọi gdb, trả trace JSON (điểm vào trong sandbox)
  gdb_tracer.py                   #   chạy trong gdb: ghi trạng thái từng bước
  detect_techniques.py            #   91 luật nhận diện kỹ thuật + độ phức tạp
sandbox/                          # jail chạy code người dùng (namespace, cgroup, seccomp), bước 3
  cpviz_sandbox/agent.py          #   worker agent: nhận việc từ API qua HTTPS (bước 4)
api/                              # API + hàng đợi (FastAPI, Postgres, Valkey), bước 4: api/README.md
worker/Dockerfile                 # ảnh worker: g++ + gdb + sandbox + engine
.claude/skills/cp-visualizer/     # skill cho Claude (dùng engine/), viewer HTML prototype
  scripts/build_viewer.py         #   trace + detection -> HTML tự chứa
  scripts/cpviz.py                #   một lệnh chạy cả trace + nhận diện + viewer
  references/cp-knowledge-base.md #   bản đồ kiến thức CP (L1–L5, dấu hiệu code)
  references/trace-schema.md      #   định dạng trace JSON
.claude/agents/                   # subagent chuyên trách
.claude/commands/visualize.md     # /visualize <file.cpp> [input]
samples/                          # code CP mẫu + input
tests/test_cpviz.py               # test hồi quy engine
tools/package_skill.py            # đóng gói skill thành file .skill tự chứa
docs/                             # lộ trình, phạm vi MVP, nghiên cứu, công cụ Claude
  feature-map.md                  #   bản đồ tính năng: luồng người dùng -> file -> cách tái hiện
specs/NNN-ten-tinh-nang/          # spec.md, plan.md, tasks.md (quy trình kiểu Spec Kit)
.claude/skills/verify-app/        # skill tự kiểm chứng: test + bật app + bấm thử + đọc log
```

## Lệnh thường dùng

```bash
# chạy trọn gói trên một file
python3 .claude/skills/cp-visualizer/scripts/cpviz.py samples/segment_tree.cpp \
        --input samples/segment_tree.in --html out/segment_tree.html

# chỉ nhận diện kỹ thuật
python3 engine/cpviz_engine/detect_techniques.py samples/lca.cpp --pretty

# test hồi quy (thêm --trace để test cả tracer, cần g++ + gdb)
python3 tests/test_cpviz.py --trace
```

Yêu cầu: Python 3.10+, g++, gdb có Python (Ubuntu: `apt install g++ gdb`). Không cần pip.

## Quy ước

- Văn bản hiển thị cho người dùng: tiếng Việt. Tên biến/hàm trong code: tiếng Anh.
- Mỗi thay đổi là một commit có message mô tả rõ làm gì và vì sao (`loại(phạm vi): tóm tắt`).
- Mỗi luật nhận diện mới phải có ít nhất 1 file mẫu trong `samples/` và 1 dòng trong
  `EXPECTED` của `tests/test_cpviz.py`. Chạy test trước khi commit.
- Không thêm dependency ngoài thư viện chuẩn Python cho phần lõi (tracer, detector).
- Code người dùng **luôn chạy trong sandbox** khi lên server (isolate / Judge0 / container
  dùng một lần, giới hạn CPU, RAM, thời gian, không mạng).
- Worker không bao giờ chạm Postgres/Valkey và không giữ bí mật nào ngoài token worker; mọi
  thứ worker gửi về là dữ liệu không tin cậy, API kiểm tra lại (api/README.md).
- detect() chạy trên máy API với code không tin cậy: luật mới phải giữ chi phí gần tuyến tính
  (`engine/tests/test_detect_hardening.py`).

## Cách làm việc với AI (bắt buộc cho mọi phiên Claude/agent)

Nguồn: 4 video về vibe coding mà chủ dự án chọn (GitHub Spec Kit; series của Lauren Tan,
kỹ sư SpaceX/Cursor). Mục tiêu: repo không thành "đống chắp vá" khi phần lớn code do AI viết.

1. **Spec trước, code sau.** Tính năng mới (một bước lộ trình, một màn hình, một endpoint)
   bắt đầu bằng `specs/NNN-ten-tinh-nang/` gồm `spec.md` (cái gì, vì sao, tiêu chí nghiệm
   thu), `plan.md` (thiết kế, file nào), `tasks.md` (việc nhỏ có mã T001…, tick khi xong).
   Chưa có spec được duyệt thì chưa viết code. Mẫu: `specs/006-ai-explanation/`.
2. **Sửa lỗi: tìm nguyên nhân gốc trước.** Tái hiện lỗi (test đỏ hoặc các bước trong
   `docs/feature-map.md`), ghi nguyên nhân vào mô tả PR, rồi mới sửa. Không vá triệu chứng.
3. **Một tính năng = một thư mục.** Code mới của một tính năng (logic, dữ liệu, giao diện,
   test) nằm chung một thư mục: `api/cpviz_api/<tinh_nang>/`, `web/src/features/<tinh-nang>/`.
   Không rải code của tính năng sang thư mục khác; chỉ nối vào chỗ có sẵn (router, `App.tsx`)
   bằng vài dòng. Code cũ chưa theo kiểu này: không di chuyển hàng loạt, chỉ gom lại khi đang
   sửa đúng phần đó.
4. **Không viết comment lặp lại code.** Cấm comment kiểu `// tăng count lên 1`,
   `// hàm này gửi tin`, `// đừng xoá nha`. Comment chỉ để ghi *vì sao* (ràng buộc bảo mật,
   giới hạn ngoài, nguồn số liệu) mà đọc code không thấy được. Comment sai lệch làm các
   phiên AI sau hiểu sai, nên khi sửa code thì sửa hoặc xoá comment đi kèm.
5. **Nhắc lần 2 thì thành luật tự động.** Lỗi nào phải nhắc AI lần thứ hai thì biến thành
   kiểm tra chạy trên CI (test, lint, script trong `.github/workflows/`) thay vì thêm câu dặn.
   Ghi luật mới vào bảng "Luật đã tự động hoá" dưới đây.
6. **Tự kiểm chứng trước khi báo xong.** Thay đổi đụng tới hành vi app thì làm theo skill
   `verify-app` (`.claude/skills/verify-app/SKILL.md`): chạy test, bật app, tự bấm luồng chính
   bằng Playwright, đọc log. Báo kết quả thật (kể cả lỗi), không báo "chắc chạy được".
7. **Bản đồ tính năng luôn đúng.** Thêm hoặc đổi một luồng người dùng thì cập nhật
   `docs/feature-map.md` trong cùng PR.
8. **Bộ chấm ẩn danh.** Bộ dữ liệu dùng để chấm chất lượng AI (ví dụ bộ chuẩn giải thích ở
   bước 6) đặt tên tự nhiên, không chứa chữ `eval`, `test_ai`, `benchmark` trong đường dẫn
   hay nội dung gửi cho model, để model không nhận ra mình đang bị chấm.

### Luật đã tự động hoá

| Luật | Kiểm tra ở |
|---|---|
| Luật nhận diện mới có mẫu + dòng `EXPECTED` | `tests/test_cpviz.py` (CI `engine.yml`) |
| `detect()` gần tuyến tính với code xấu | `engine/tests/test_detect_hardening.py` |
| Chuỗi giao diện nằm trong file ngôn ngữ, đủ vi/en | `web/src/__tests__/i18n.test.ts` |
| Luồng chính trên app chạy thật | `web/e2e/` (CI `web.yml`, job e2e) |
| Giải thích AI chỉ hiện đoạn có trích dòng/bước/code đúng | `api/cpviz_api/explain/tests/` (CI `api.yml`) |
| Comment chèn lệnh nằm trong khối dữ liệu, không đổi lời dặn hệ thống | `api/cpviz_api/explain/tests/test_api.py` |
| Khoá Claude không lộ trong lỗi hay log | `api/cpviz_api/explain/tests/test_claude.py` |
| Lời giải thích hiện bằng text node (HTML không thành thẻ) | `web/src/features/explain/__tests__/richText.test.ts` |

## Lộ trình

- **MVP:** web app (editor + viewer hiện tại), backend chạy `trace_cpp` trong sandbox,
  LLM giải thích dựa trên trace + detection.
- **v1:** thêm hình vẽ ngữ nghĩa (đồ thị từ adjacency list, bảng DP có mũi tên phụ thuộc,
  cây đệ quy/DAG memo, deque/stack), tóm tắt trace dài bằng keyframe, quiz sinh từ code.
- **v2:** model phân loại kỹ thuật huấn luyện trên lời giải Codeforces/CSES gán nhãn theo
  taxonomy của `cp-knowledge-base.md`; chạy C++ trong trình duyệt bằng WebAssembly.

Chi tiết: `docs/research-report.md`, `docs/claude-tooling.md`.
