# CP-visualizer

Ứng dụng giúp người học lập trình thi đấu hiểu code chạy thế nào: người dùng gửi code C++
và input, app chạy thật từng bước, vẽ cấu trúc dữ liệu theo ý nghĩa thuật toán (cây, rừng,
đồ thị, bảng DP), và chỉ ra các kỹ thuật được dùng trong code kèm giải thích tiếng Việt.

## Cấu trúc repo

```
sandbox/      chạy code người dùng an toàn: jail (namespace, cgroup, seccomp) + gdb trace
worker/       Dockerfile của worker
docs/         lộ trình và thiết kế
.github/      CI: test sandbox trên GitHub Actions
```

Lộ trình 8 bước và trạng thái từng bước: [`docs/roadmap.md`](docs/roadmap.md).
Thiết kế và kết quả test sandbox: [`sandbox/README.md`](sandbox/README.md).

## Chạy thử nhanh

Cần Linux, quyền root, `g++`, `gdb`, `python3` ≥ 3.12, `libseccomp2`.

```bash
cd sandbox
sudo python3 -m pytest tests -v          # 20 bài test
sudo python3 -m cpviz_sandbox check      # trace một bài mẫu trong sandbox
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
