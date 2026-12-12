# Lộ trình: từ prototype đến app cho người khác dùng

Bản trực quan: Whiteboard "Lộ trình CP Visualizer thành app thật"
(https://claude.ai/artifact/GQ9nKhR1L45ASAN7Y4VwhS).

| # | Bước | Nội dung chính | Trạng thái |
|---|---|---|---|
| 1 | Chốt phạm vi MVP | Chỉ C++, ≤ 3.000 bước, chưa đăng nhập, có link chia sẻ | Đã chốt |
| 2 | Đóng gói engine | Package `trace(code, stdin)`, `detect(code)`; JSON Schema cho `trace.json` có số phiên bản; test hồi quy trên CI | Xong (`engine/`), chờ review PR |
| 3 | Sandbox worker | Không mạng, không root, giới hạn CPU/RAM/tiến trình; gdb chạy được bên trong; chịu được code phá hoại | Xong (`sandbox/`), đã chạy trong Docker cgroup v1 + v2, đã ghép engine thật |
| 4 | API + hàng đợi | FastAPI + Redis; `POST /runs` trả mã job; cache theo hash(code + input); rate limit theo IP; Postgres lưu run và link chia sẻ | |
| 5 | Frontend | Next.js + Monaco; viewer đọc `trace.json`; màn hình riêng cho lỗi biên dịch, crash, quá thời gian, quá số bước | |
| 6 | AI giải thích | LLM chỉ nhận code + nhãn + trace tóm tắt, chỉ trích dòng code có thật; cache, giới hạn lượt; comment trong code là dữ liệu, không phải lệnh | |
| 7 | Deploy | 1 VPS + docker compose, Caddy HTTPS, Sentry, backup DB; worker đặt trên máy riêng | |
| 8 | Beta | 10–30 người học CP (VNOI, CLB tin học); nút "nhãn này sai" để thu dữ liệu cho model v2 | |

## Kiến trúc MVP

```
Trình duyệt (Monaco + viewer)
   │ code + stdin
   ▼
API (FastAPI, rate limit, cache) ──► Hàng đợi (Redis) ──► Worker sandbox (g++ + gdb tracer, không mạng)
                                                              │ trace.json + nhãn (không tin cậy)
                                                              ▼
                                       Kiểm tra schema, lưu Postgres ──► LLM giải thích (neo vào trace)
```
