# Công cụ cho Claude dùng trong dự án (12/2026)

Các repo GitHub làm cho Claude (Claude Code / claude.ai): skills, plugins, MCP servers,
subagents. Đánh dấu: ✅ đã tích hợp vào bộ khởi đầu · ⭐ nên cài ngay · ○ cài khi cần.

## 1. Đã tích hợp sẵn trong bộ khởi đầu

| | Thành phần | Ở đâu | Làm gì |
|---|---|---|---|
| ✅ | Skill `cp-visualizer` (tự viết cho dự án) | `.claude/skills/cp-visualizer/` | Trace C++ bằng gdb, nhận diện 91 kỹ thuật CP, dựng viewer HTML |
| ✅ | 4 subagent | `.claude/agents/` | cp-algorithm-expert, trace-engine-engineer, viz-frontend-engineer, pedagogy-reviewer |
| ✅ | Lệnh `/visualize` | `.claude/commands/visualize.md` | Chạy skill trên một file và tóm tắt |
| ✅ | `.mcp.json` | gốc repo | Khai báo Context7, Playwright, GitHub MCP (cần Node 20+, biến môi trường `GITHUB_PAT`) |

## 2. MCP servers

| | Repo | Dùng cho dự án này | Cài (Claude Code) |
|---|---|---|---|
| ⭐ | `upstash/context7` | Tra tài liệu mới nhất của thư viện (React, D3, Monaco, FastAPI…) khi code frontend/backend | đã có trong `.mcp.json`; hoặc `npx ctx7 setup --claude` |
| ⭐ | `microsoft/playwright-mcp` | Claude tự mở viewer, bấm tua, chụp ảnh để kiểm tra giao diện | đã có trong `.mcp.json` |
| ⭐ | `github/github-mcp-server` | Issue, PR, CI ngay trong Claude Code | đã có trong `.mcp.json` (cần PAT) |
| ○ | `schuay/gdb-mcp` | Cho agent tự debug C++ bằng gdb (breakpoint, step, đọc biến), hỗ trợ rr để tua ngược | `uv tool install git+https://github.com/schuay/gdb-mcp.git` |
| ○ | `wrale/mcp-server-tree-sitter` hoặc `tree-sitter-analyzer` | Phân tích AST C++ — nền cho bộ nhận diện thế hệ 2 (thay regex) | `pip install mcp-server-tree-sitter` |
| ○ | Codeforces MCP (`spr7a/cf-mcp`, `mohamed-hanfy/codeforces-mcp` — Docker `mohamed2x/codeforces-mcp`, …) | Lấy đề, tag, submission để làm dữ liệu test/huấn luyện | xem README từng repo |
| ○ | Manim MCP (`Stelath/manim-mcp`, `abhiemj/manim-mcp-server`) | Xuất video giải thích từ trace (tính năng phụ, sau MVP) | cần Manim + LaTeX |

## 3. Plugins & skills chính thức của Anthropic

| | Nguồn | Plugin/skill | Dùng cho |
|---|---|---|---|
| ⭐ | `anthropics/claude-plugins-official` | `feature-dev` | Quy trình làm tính năng có agent khám phá code, kiến trúc, review |
| ⭐ | ″ | `frontend-design` | Giao diện viewer/web app đẹp, tránh mẫu "AI generic" |
| ⭐ | ″ | `code-review` | Review PR |
| ○ | ″ | `skill-creator`, `plugin-dev`, `mcp-server-dev` | Khi viết thêm skill/plugin/MCP cho dự án |
| ○ | `anthropics/skills` | `webapp-testing`, `mcp-builder`, `skill-creator` | Mẫu tham khảo; cài bằng `/plugin marketplace add anthropics/skills` |

Cài plugin chính thức trong Claude Code: `/plugin install feature-dev@claude-plugins-official`
(marketplace chính thức được đăng ký sẵn). Marketplace cũ `anthropics/claude-code` đã ngừng.

## 4. Danh sách tổng hợp để tìm thêm

- `hesreallyhim/awesome-claude-code` — skills, hooks, slash command, orchestrator, plugin
- `ComposioHQ/awesome-claude-skills`, `travisvn/awesome-claude-skills`, `VoltAgent/awesome-agent-skills`
- `anthropics/claude-plugins-community` — marketplace cộng đồng (`/plugin marketplace add anthropics/claude-plugins-community`)

## 5. Không phải "cho Claude" nhưng cần cho sản phẩm

- `judge0/judge0` (dùng sandbox `isolate`, từng dùng ở IOI) — chạy code người dùng an toàn trên server
- `IBM/Project_CodeNet`, `githubg0/mvg` (dataset ALG-109) — dữ liệu huấn luyện bộ nhận diện
- `itsdawei/dpvis` — tham khảo cách trực quan hoá DP
