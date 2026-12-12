# Lộ trình: từ prototype đến app cho người khác dùng

Bản trực quan: Whiteboard "Lộ trình CP Visualizer thành app thật"
(https://claude.ai/artifact/GQ9nKhR1L45ASAN7Y4VwhS).

| # | Bước | Nội dung chính | Trạng thái |
|---|---|---|---|
| 1 | Chốt phạm vi MVP | Chỉ C++, ≤ 3.000 bước, chưa đăng nhập, có link chia sẻ | Đã chốt |
| 2 | Đóng gói engine | Package `trace(code, stdin)`, `detect(code)`; JSON Schema cho `trace.json` có số phiên bản; test hồi quy trên CI | Xong (`engine/`), chờ review PR |
| 3 | Sandbox worker | Không mạng, không root, giới hạn CPU/RAM/tiến trình; gdb chạy được bên trong; chịu được code phá hoại | Xong (`sandbox/`), đã chạy trong Docker cgroup v1 + v2, đã ghép engine thật |
| 4 | API + hàng đợi | FastAPI; hàng đợi Postgres (worker nhận việc qua HTTPS, không chạm DB); `POST /runs` trả mã lượt; SSE; cache theo hash(code + input + chuẩn + engine); rate limit theo trình duyệt + IP; link chia sẻ có mã xoá | Xong (`api/`, agent trong `sandbox/`), chờ review PR |
| 5 | Frontend | Vite + React + Monaco (SPA tĩnh, Caddy phục vụ); viewer đọc `trace.json`; màn hình riêng cho lỗi biên dịch, crash, quá thời gian, quá số bước; `compose.yml` chạy cả app trên một máy | Xong (`web/`, `compose.yml`), chờ review PR |
| 6 | AI giải thích | LLM chỉ nhận code + nhãn + trace tóm tắt, chỉ trích dòng code có thật; cache, giới hạn lượt; comment trong code là dữ liệu, không phải lệnh | Đang làm: lõi API + giao diện (US1, US3, US4, lỗi dịch) xong trong PR `feat/ai-explanation`; còn US2 (đoạn bước, hàm liên kết) và bộ câu hỏi chuẩn. Spec: `specs/006-ai-explanation/` |
| 7 | Deploy | 1 VPS + docker compose, Caddy HTTPS, Sentry, backup DB; worker đặt trên máy riêng | |
| 8 | Beta | 10–30 người học CP (VNOI, CLB tin học); nút "nhãn này sai" để thu dữ liệu cho model v2 | |

## Kiến trúc MVP

```
Trình duyệt (Monaco + viewer)
   │ code + stdin
   ▼
API (FastAPI, rate limit Valkey, cache, nhận diện kỹ thuật) ──► Hàng đợi (bảng runs trong Postgres)
   ▲  │ trace gzip, SSE trạng thái, link chia sẻ                    │ lease qua HTTPS (token worker)
   │  ▼                                                              ▼
Kiểm tra trace (validate_trace), lưu Postgres ◄── kết quả ── Worker agent → jail (g++ + gdb tracer, không mạng)
   │                                                     (không tin cậy)
   ▼
LLM giải thích (bước 6, neo vào trace)
```
