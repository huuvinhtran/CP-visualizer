---
name: verify-app
description: Tự kiểm chứng một thay đổi trên CP Visualizer như người dùng thật trước khi báo xong. Dùng sau khi sửa engine, sandbox, API hoặc giao diện, hoặc khi cần tái hiện một lỗi theo docs/feature-map.md.
---

# Tự kiểm chứng thay đổi

Mục tiêu: không báo "xong" khi chưa thấy tận mắt. Làm đủ các bước hợp với phần đã sửa, ghi
lại lệnh đã chạy và kết quả thật (kể cả lỗi) vào mô tả PR hoặc câu trả lời.

## 1. Chọn phạm vi

Mở `docs/feature-map.md`, tìm các luồng (L1, L2…) mà thay đổi đụng tới. Mỗi luồng có cột
"Test canh" và "Tái hiện": đó là danh sách việc phải làm ở bước 2–4.

## 2. Test nhanh (không cần Docker)

| Đã sửa | Lệnh |
|---|---|
| `engine/` | `python3 tests/test_cpviz.py --trace` và `python3 -m pytest engine/tests -q` |
| `sandbox/` | `sudo python3 -m pytest sandbox/tests -q` (cần quyền root cho namespace, cgroup) |
| `api/` | `python -m pytest api/tests -q -m "not sandbox"` (cần Postgres + Valkey, xem `api/README.md`) |
| `web/` | `cd web && npm test && npm run build` |

Đỏ thì dừng, tìm nguyên nhân gốc, sửa, chạy lại đúng test đỏ.

## 3. Bật app thật

```bash
docker compose up -d --build
docker compose ps        # api phải "healthy", worker "running"
```

App ở http://localhost:8080, API ở http://localhost:8000/api/docs. Chi tiết và cách xử lý lỗi
khởi động: `docs/chay-thu.md`.

## 4. Bấm thử như người dùng

Dùng Playwright MCP (đã khai báo trong `.mcp.json`) hoặc trình duyệt:

1. Mở http://localhost:8080, chọn một ví dụ liên quan tới thay đổi, bấm **▶ Chạy**.
2. Đi qua các bước "Tái hiện" của từng luồng đã chọn ở bước 1.
3. Đo thời gian từ lúc bấm Chạy tới lúc thấy bước đầu (mục tiêu MVP: p95 ≤ 15 s).
4. Mở console của trình duyệt: không được có lỗi đỏ mới.
5. Chụp màn hình trạng thái cuối nếu thay đổi có phần giao diện.

Muốn chạy cả bộ e2e: `cd web && npm run e2e` (khoảng vài phút, xem `web/playwright.config.ts`).

## 5. Đọc log

```bash
docker compose logs --tail 200 api worker
```

Tìm `Traceback`, `ERROR`, HTTP 5xx, và cảnh báo mới so với trước thay đổi.

## 6. Báo kết quả

Ghi ngắn: luồng đã thử, lệnh đã chạy, đạt hay không, ảnh chụp (nếu có), lỗi còn lại.
Bước nào không làm được (ví dụ máy không có Docker) thì nói rõ là đã bỏ qua và vì sao.
Xong thì `docker compose down` (giữ dữ liệu) để trả lại máy.
