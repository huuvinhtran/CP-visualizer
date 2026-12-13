# Bản đồ tính năng

Mỗi luồng người dùng: đi qua những file nào, test nào canh nó, và cách tái hiện bằng tay
hoặc bằng agent (Playwright) trên app chạy bằng `docker compose up -d --build`
(http://localhost:8080, API http://localhost:8000/api/docs). Thêm hoặc đổi luồng thì sửa file
này trong cùng PR.

Ký hiệu: **W** = `web/src/`, **A** = `api/cpviz_api/`, **E** = `engine/cpviz_engine/`,
**S** = `sandbox/cpviz_sandbox/`.

## Luồng chạy code (đường chính)

| # | Luồng | File chính | Test canh | Tái hiện |
|---|---|---|---|---|
| L1 | Mở trang, soạn code, chọn ví dụ, giữ bản nháp | W `pages/EditorPage.tsx`, `components/CodeEditor.tsx`, `components/MonacoEditor.tsx`, `examples/`, `lib/storage.ts` | `e2e/misc.spec.ts` (bản nháp), `e2e/examples.spec.ts` | Mở `/`, chọn "Ví dụ…", tải lại trang: code còn nguyên |
| L2 | Bấm Chạy → xếp hàng → biên dịch → chạy | W `lib/api.ts`, `lib/store.ts`, `features/motion/JudgeStatus.tsx` (màn hình chờ 4 giai đoạn kiểu online judge); A `routes_public.py` (`POST /runs`, `GET /runs/{id}/events` SSE), `runs.py`, `queue.py`, `events.py`, `ratelimit.py` | `api/tests/test_runs.py`, `test_events.py`, `e2e/queue.spec.ts`, `e2e/motion.spec.ts` ("màn hình chờ kiểu online judge") | Bấm **Chạy** ở đầu trang hoặc Ctrl+Enter; thấy gửi code → xếp hàng (kèm vị trí) → biên dịch và chạy → tải kết quả, có số giây đã chờ; kết quả sau 1–3 s |
| L3 | Worker nhận việc, chạy trong jail, gửi trace | S `agent.py`, `jail.py`, `job.py`, `limits.py`; E `trace_cpp.py`, `gdb_tracer.py`; A `routes_internal.py` (`/internal/v1/lease`, `heartbeat`, `result`), `results.py` | `sandbox/tests/`, `api/tests/test_worker_api.py`, `test_agent_e2e.py` | `docker compose logs -f worker api` khi bấm Chạy |
| L4 | Nhận diện kỹ thuật + nhãn | E `detect_techniques.py`; A `_detect_runner.py`, `engine_bridge.py`; W `components/Techniques.tsx` | `tests/test_cpviz.py`, `engine/tests/test_detect_hardening.py` | Chạy `samples/segment_tree.cpp`: nhãn Segment tree hiện ở đầu viewer |
| L5 | Xem trace từng bước, có hoạt ảnh và dòng "Bước này" | W `components/Viewer.tsx`, `Controls.tsx`, `CodeView.tsx`, `VarsPanel.tsx`, `ValueView.tsx`, `Semantic.tsx`, `lib/trace.ts`; chuyển động và lời kể trong `features/motion/` (`useStepMotion.ts`, `planSeq.ts`, `hooks.ts`, `useTreeMotion.ts`, `ExecBar.tsx`, `describeStep.ts`, `StepNarration.tsx`) | `e2e/navigation.spec.ts`, `e2e/mobile.spec.ts`, `e2e/motion.spec.ts`, `src/features/motion/__tests__/` | ←/→, gõ số bước, bấm dòng, **Bước qua** (F10), **Ra khỏi hàm** (Shift+F11), **Phát** để tự chạy, ‹ › cạnh biến. Đi một bước: ô đổi chỗ trượt, ô bị lấy khỏi hàng đợi mờ đi, dòng "Bước này" kể thay đổi; End, kéo thanh tua hoặc bật giảm chuyển động thì đổi ngay (`specs/008-animated-viewer/`) |
| L6 | Đoán dòng tiếp theo | W `components/Viewer.tsx`, `CodeView.tsx` | `e2e/navigation.spec.ts` ("chế độ đoán dòng tiếp theo") | Bật ô "Đoán dòng tiếp theo", bấm một dòng |
| L7 | Màn hình lỗi (CE, RE, TLE, quá bước, MLE, output vô hạn, API lỗi) | W `components/Outcome.tsx`, `ResultBanner.tsx`, `lib/diagnostics.ts`; A `errors.py` | `e2e/errors.spec.ts` | Ví dụ "Chia cho 0"; code `while(1);` |

## Chia sẻ và phản hồi

| # | Luồng | File chính | Test canh | Tái hiện |
|---|---|---|---|---|
| L8 | Tạo link chia sẻ, mở, sửa và chạy lại, xoá bằng mã xoá | W `components/ShareDialog.tsx`, `pages/SharePage.tsx`, `lib/router.ts`; A `shares.py`, `routes_public.py` (`/runs/{id}/share`, `/shares/{slug}`) | `api/tests/test_shares_feedback.py`, `e2e/share.spec.ts` | Chạy xong bấm **Chia sẻ**, mở link ở tab ẩn danh |
| L9 | Báo "nhãn này sai" | W `components/Techniques.tsx` (⚑); A `routes_public.py` (`POST /feedback`, kind `label_wrong`) | `api/tests/test_shares_feedback.py` | Bấm ⚑ cạnh một nhãn |

## Hạ tầng và trang phụ

| # | Luồng | File chính | Test canh | Tái hiện |
|---|---|---|---|---|
| L10 | Đổi ngôn ngữ vi/en | W `i18n/index.ts`, `i18n/messages/*.json`, `components/Header.tsx` | `src/__tests__/i18n.test.ts`, `e2e/misc.spec.ts` | Bấm "English" ở cuối trang |
| L11 | Điều khoản, quyền riêng tư | W `pages/LegalPage.tsx` | | Mở link ở chân trang |
| L12 | Bảo mật trang (CSP, header, nội dung người dùng hiện nguyên văn) | `web/Caddyfile`; W mọi chỗ hiển thị output | `e2e/security.spec.ts` | `curl -I http://localhost:8080` |
| L13 | Phiên trình duyệt, rate limit, chế độ chỉ xem, cấu hình | A `identity.py`, `ratelimit.py`, `maintenance.py`, `config.py` (`GET /config`, `POST /session`) | `api/tests/test_units.py`, `test_maintenance.py` | `GET http://localhost:8000/api/v1/config` |

## Sắp có

| # | Luồng | Spec |
|---|---|---|
| L14 | Bấm **Giải thích** để nhận giải thích AI neo vào trace | `specs/006-ai-explanation/` |
