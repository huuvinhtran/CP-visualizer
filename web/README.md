# web: giao diện (bước 5 của lộ trình)

Vite 8 + React 19 + TypeScript, build ra file tĩnh; Caddy phục vụ cùng origin với API
(`web/Caddyfile`). Chạy cả app: [`docs/chay-thu.md`](../docs/chay-thu.md).

```
src/
  App.tsx, main.tsx       router tối giản: /vi/, /vi/s/<slug>, /vi/terms, /vi/privacy (+ /en/...)
  i18n/                   F13: mọi chuỗi giao diện trong messages/vi.json, en.json
  lib/api.ts              gọi API bước 4: POST /runs, SSE /events (dự phòng hỏi mỗi giây), trace, share
  lib/store.ts            Zustand: trace, bước hiện tại, tự chạy, chế độ đoán
  lib/trace.ts            điều hướng trace dài, ?step=N an toàn, gợi ý hình ngữ nghĩa
  lib/monaco.ts           Monaco đóng gói cùng app (không CDN), chỉ cú pháp C++
  components/Viewer.tsx   code 2 mũi tên + thanh tua + panel; điện thoại: 3 tab Code/Hình/Vào-ra
  components/Semantic.tsx segment tree (nút theo đoạn [l,r]), DSU (rừng), Fenwick
  components/ValueView.tsx biến đơn, mảng/vector (mũi tên chỉ số), map, struct, bảng 2 chiều
  components/ResultBanner.tsx màn hình lỗi: CE, RE (+ giải thích tín hiệu), TLE (+ dòng nóng),
                          MLE, vượt output, quá số bước, lỗi hệ thống
  pages/                  EditorPage, SharePage, LegalPage
  examples/               ví dụ có sẵn (thêm 4 bài từ ../samples)
```

```bash
npm install
npm run dev         # http://localhost:5173, /api → http://127.0.0.1:8000 (đổi bằng CPVIZ_API=...)
npm test            # vitest: điều hướng trace, ?step, gợi ý hình, lỗi g++, file ngôn ngữ
npm run build       # kiểm tra kiểu + dist/
npm run e2e         # Playwright trên app đang chạy (docker compose up), mặc định http://localhost:8080
                    # lần đầu: npx playwright install chromium (hoặc CHROME_PATH=/đường/dẫn/chrome)
```

`e2e/` (44 bài, máy tính + Pixel 7): mọi ví dụ cho đúng stdout, điều hướng (phím, ô số bước,
bấm dòng, F10/Shift+F11, nhảy theo biến, tự chạy, đoán dòng), màn hình lỗi (CE, RE, TLE, quá
số bước, MLE, vượt output, API lỗi, SSE hỏng), chia sẻ (`?step` lạ, sửa và chạy lại, xoá),
XSS/CSP/SSE qua Caddy, hàng đợi + huỷ chờ, tiếng Anh, điện thoại, hiệu năng trace 3.000 bước.
CI (`web.yml`, job `e2e`) dựng cả app bằng `compose.yml` rồi chạy bộ này.

## Quy tắc

- Mọi chuỗi từ trace/API (code, output, tên biến, lỗi biên dịch) là dữ liệu không tin cậy: chỉ
  hiển thị qua text node của React, không `innerHTML`/`dangerouslySetInnerHTML`.
- `?step=N` trong URL được kẹp vào [1, số bước].
- CSP `script-src 'self'` (Caddyfile): không script ngoài, không analytics bên thứ ba.
- Thêm chuỗi giao diện: thêm khoá vào cả `vi.json` và `en.json` (test kiểm tra cùng bộ khoá
  và cùng biến `{x}`).
- Phím tắt không dùng phím chữ (đụng Telex/VNI) và tắt khi đang gõ trong editor/ô nhập.

## Còn lại

- Turnstile: khi API trả 401 `session_required` hiện chỉ báo tải lại trang (Turnstile đang tắt).
- Kiểm thử gõ tiếng Việt (UniKey/Telex) trong Monaco trên Windows/macOS thật.
- Monaco chiếm ~1 MB gzip: tải riêng chỉ ở trang editor; có thể cắt bớt tính năng sau.
