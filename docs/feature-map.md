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
| L2 | Bấm Chạy → xếp hàng → biên dịch → chạy | W `lib/api.ts`, `lib/store.ts`; A `routes_public.py` (`POST /runs`, `GET /runs/{id}/events` SSE), `runs.py`, `queue.py`, `events.py`, `ratelimit.py` | `api/tests/test_runs.py`, `test_events.py`, `e2e/queue.spec.ts` | Bấm **▶ Chạy** hoặc Ctrl+Enter; thấy trạng thái đổi, kết quả sau 1–3 s |
| L3 | Worker nhận việc, chạy trong jail, gửi trace | S `agent.py`, `jail.py`, `job.py`, `limits.py`; E `trace_cpp.py`, `gdb_tracer.py`; A `routes_internal.py` (`/internal/v1/lease`, `heartbeat`, `result`), `results.py` | `sandbox/tests/`, `api/tests/test_worker_api.py`, `test_agent_e2e.py` | `docker compose logs -f worker api` khi bấm Chạy |
| L4 | Nhận diện kỹ thuật + nhãn | E `detect_techniques.py`; A `_detect_runner.py`, `engine_bridge.py`; W `components/Techniques.tsx` | `tests/test_cpviz.py`, `engine/tests/test_detect_hardening.py` | Chạy `samples/segment_tree.cpp`: nhãn Segment tree hiện ở đầu viewer |
| L5 | Xem trace từng bước | W `components/Viewer.tsx`, `Controls.tsx`, `CodeView.tsx`, `VarsPanel.tsx`, `ValueView.tsx`, `Semantic.tsx`, `lib/trace.ts` | `e2e/navigation.spec.ts`, `e2e/mobile.spec.ts` | ←/→, gõ số bước, bấm dòng, F10/Shift+F11, ‹ › cạnh biến |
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

## Giải thích bằng AI (bước 6, spec `specs/006-ai-explanation/`)

| # | Luồng | File chính | Test canh | Tái hiện |
|---|---|---|---|---|
| L14 | Bấm **✨ Giải thích** → hỏi đồng ý (một lần mỗi trình duyệt) → giải thích hiện từng đoạn, trích `dòng n` tô code, `bước n` nhảy tới bước; giải thích cả lượt lỗi dịch | W `features/explain/` (`ExplainPanel.tsx`, `explainApi.ts`, `RichText.tsx`, `consent.ts`), `components/Outcome.tsx`; A `explain/` (`router.py`: `POST /runs/{id}/explain`, `POST /shares/{slug}/explain` SSE; `prompt.py`, `summarize.py`, `citations.py`, `explainer.py`, `store.py`) | `api/cpviz_api/explain/tests/`, `web/src/features/explain/__tests__/`, `e2e/explain.spec.ts` | `docker compose up -d` (không khoá = AI giả lập), chạy một ví dụ, bấm **✨ Giải thích**; `docker compose logs api \| grep explain` |
| L15 | 👍 / 👎 / Báo cáo một giải thích | W `features/explain/ExplainPanel.tsx`; A `routes_public.py` (`POST /feedback`, kind `ai_up` / `ai_down` / `ai_report` + `explanation_id`) | `e2e/explain.spec.ts` | Sau khi giải thích xong, bấm 👍 |
| L16 | Trần chi phí: hết lượt/ngày của trình duyệt (429 `ai_quota`), hết ngân sách USD/ngày hoặc Anthropic báo chạm spend limit (503 `ai_paused` tới 0h UTC) | A `explain/budget.py`, `ratelimit.py`; W `i18n/messages/*.json` (`err.ai_*`) | `api/cpviz_api/explain/tests/test_api.py` | `CPVIZ_AI_PER_BROWSER_DAILY=1`, bấm Giải thích cho hai code khác nhau |

## Sắp có

| # | Luồng | Spec |
|---|---|---|
| L17 | Giải thích một đoạn bước / một hàm, tuỳ chọn "Hàm này và các thành phần liên kết" (US2) | `specs/006-ai-explanation/` (T040–T042) |
