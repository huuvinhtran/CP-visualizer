# CP-visualizer

Ứng dụng giúp người học lập trình thi đấu hiểu code chạy thế nào: người dùng gửi code C++
và input, app chạy thật từng bước, vẽ cấu trúc dữ liệu theo ý nghĩa thuật toán (cây, rừng,
đồ thị, bảng DP), và chỉ ra các kỹ thuật được dùng trong code kèm giải thích tiếng Việt.

## Cấu trúc repo

```
engine/       lõi: trace C++ bằng gdb, nhận diện 91 kỹ thuật CP, schema trace.json v1
sandbox/      chạy code người dùng an toàn: jail (namespace, cgroup, seccomp) + engine;
              worker agent nhận việc từ API qua HTTPS
api/          API + hàng đợi (FastAPI, Postgres, Valkey): lượt chạy, SSE, trace, link chia sẻ
worker/       Dockerfile của worker
web/          giao diện: Vite + React + Monaco, trình xem trace, trang chia sẻ (Caddy phục vụ)
compose.yml   chạy toàn bộ app trên một máy để dùng thử
.claude/      skill, subagent, lệnh cho Claude Code; viewer HTML prototype
samples/      code CP mẫu; tests/ test hồi quy bộ khởi đầu
tools/        đóng gói skill
docs/         lộ trình, nghiên cứu và thiết kế
.github/      CI: engine, sandbox (cả trong Docker), api (Postgres + Valkey thật, agent + jail thật), web
```

Lộ trình 8 bước và trạng thái từng bước: [`docs/roadmap.md`](docs/roadmap.md).
Engine và định dạng trace: [`engine/README.md`](engine/README.md).
Thiết kế và kết quả test sandbox: [`sandbox/README.md`](sandbox/README.md).
API, hàng đợi, endpoint và vận hành: [`api/README.md`](api/README.md).
Giao diện: [`web/README.md`](web/README.md).

## Dùng thử app (Docker)

Cần Docker (Windows/macOS: Docker Desktop). Hướng dẫn chi tiết: [`docs/chay-thu.md`](docs/chay-thu.md).

```bash
docker compose up -d --build     # lần đầu vài phút
# mở http://localhost:8080
docker compose down              # dừng
```

## Chạy test

Cần Linux, quyền root, `g++`, `gdb`, `python3` ≥ 3.12, `libseccomp2`.

```bash
python3 -m pytest engine/tests -v        # engine: 53 bài (cần g++, gdb, jsonschema)
cd sandbox
sudo python3 -m pytest tests -v          # sandbox: 45 bài, gồm engine thật trong jail và agent
sudo python3 -m cpviz_sandbox check      # trace một bài mẫu trong sandbox
cd ..
pip install -r api/requirements-dev.txt  # API: cần PostgreSQL + Valkey/Redis đang chạy
python3 -m pytest api/tests -m "not sandbox"   # 80 bài
sudo -E python3 -m pytest api/tests -m sandbox # 2 bài: API + agent + jail thật
```

## Prototype (bộ khởi đầu)

Prototype chạy không cần sandbox, chỉ dùng với code tin cậy. Cần Python 3, g++, gdb.

```bash
python3 .claude/skills/cp-visualizer/scripts/cpviz.py samples/segment_tree.cpp \
        --input samples/segment_tree.in --html segment_tree.html
# mở segment_tree.html bằng trình duyệt
python3 tests/test_cpviz.py --trace
```

Trên Windows: dùng WSL (Ubuntu) rồi `sudo apt install g++ gdb python3`.

Dùng với Claude Code:

- `CLAUDE.md` được nạp tự động: bối cảnh, quyết định kiến trúc, quy ước.
- Skill `cp-visualizer` được nạp tự động từ `.claude/skills/`.
- Lệnh: `/visualize samples/dijkstra.cpp samples/dijkstra.in`
- Subagent: `cp-algorithm-expert`, `trace-engine-engineer`, `viz-frontend-engineer`, `pedagogy-reviewer`.
- MCP trong `.mcp.json` (Context7, Playwright, GitHub): cần Node 20+; GitHub cần
  `export GITHUB_PAT=...`. Claude Code sẽ hỏi xác nhận trước khi bật server của dự án.
- Plugin nên cài thêm: `/plugin install feature-dev@claude-plugins-official`,
  `/plugin install frontend-design@claude-plugins-official`.

Xem `docs/research-report.md` (kiến trúc, ML, sư phạm) và `docs/claude-tooling.md`.

## Quy ước commit

Mỗi thay đổi là một commit có message mô tả rõ làm gì và vì sao, theo dạng
`loại(phạm vi): tóm tắt` (`feat`, `fix`, `test`, `docs`, `build`, `ci`, `chore`).
