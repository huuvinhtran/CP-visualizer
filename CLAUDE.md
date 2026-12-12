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

## Lộ trình

- **MVP:** web app (editor + viewer hiện tại), backend chạy `trace_cpp` trong sandbox,
  LLM giải thích dựa trên trace + detection.
- **v1:** thêm hình vẽ ngữ nghĩa (đồ thị từ adjacency list, bảng DP có mũi tên phụ thuộc,
  cây đệ quy/DAG memo, deque/stack), tóm tắt trace dài bằng keyframe, quiz sinh từ code.
- **v2:** model phân loại kỹ thuật huấn luyện trên lời giải Codeforces/CSES gán nhãn theo
  taxonomy của `cp-knowledge-base.md`; chạy C++ trong trình duyệt bằng WebAssembly.

Chi tiết: `docs/research-report.md`, `docs/claude-tooling.md`.
