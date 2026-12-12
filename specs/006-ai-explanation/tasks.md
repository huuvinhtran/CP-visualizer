# Tasks: Giải thích bằng AI (bước 6)

**Đầu vào:** `spec.md`, `plan.md`. Mã `[P]` = làm song song được (khác file, không phụ thuộc).
`[USx]` = thuộc câu chuyện người dùng nào. Tick `[x]` khi xong và đã kiểm chứng.

## Giai đoạn 0: Chủ dự án

- [x] T000 Duyệt `spec.md`, trả lời các mục [CẦN LÀM RÕ]
- [ ] T001 Tạo workspace + API key + spend limit trên Claude Console (không chặn việc code: test dùng `FakeExplainer`)

## Giai đoạn 1: Nền

- [x] T010 Kiểm tra tài liệu Anthropic hiện hành: model id, giá, structured output + streaming, prompt caching; cập nhật `plan.md`
- [x] T011 Thêm `anthropic` vào `api/requirements.txt`, biến `CPVIZ_ANTHROPIC_API_KEY`, `CPVIZ_AI_MODEL`, `CPVIZ_AI_DAILY_USD`, `CPVIZ_AI_PER_BROWSER_DAILY`, `CPVIZ_AI_FAKE` trong `api/cpviz_api/config.py`
- [x] T012 Tạo `api/cpviz_api/explain/` với `explainer.py`: giao diện `Explainer`, `FakeExplainer`
- [x] T013 [P] `explain/citations.py` + test: loại dòng ngoài 1..n, đoạn trích không khớp
- [x] T014 [P] `explain/summarize.py` + test: trace 3.000 bước xuống dưới trần token, giữ `outcome`
- [x] T015 [P] `explain/budget.py` + test: trần lượt/trình duyệt, trần USD/ngày, cờ tạm dừng
- [x] T016 `explain/store.py`: `request_key`, đọc/ghi `ai_explanations` (bảng đã có, không cần migration mới nếu đủ cột)

## Giai đoạn 2: US1 + US4, giải thích cả lời giải (MVP)

- [x] T020 [US1] `explain/prompt.py` + `PROMPT_VERSION`; test chèn lệnh qua comment (10 biến thể)
- [x] T021 [US1] `ClaudeExplainer` trong `explainer.py`: stream, chữ chia đoạn (xem plan.md), prompt caching, xử lý 429/400 spend limit
- [x] T022 [US1] `explain/router.py`: `POST /api/v1/runs/{run_id}/explain` (SSE `paragraph`/`done`/`error`), nối vào `main.py`
- [x] T029 [US1] Giải thích lượt lỗi dịch: đầu vào là code + thông báo g++ (không có trace), test với `FakeExplainer`
- [x] T023 [US1] Test API đầy đủ với `FakeExplainer`: cache, hết lượt, tạm dừng, không có khoá
- [x] T024 [P] [US1] `web/src/features/explain/explainApi.ts` + `consent.ts`
- [x] T025 [US1] `ExplainPanel.tsx`: nút, hộp đồng ý, nhãn "AI có thể sai", chữ stream, số dòng bấm được; gắn vào `Outcome.tsx` (dùng chung cho trang soạn và trang chia sẻ)
- [x] T026 [P] [US1] Chuỗi vi/en trong `i18n/messages`, trang Quyền riêng tư
- [x] T027 [US1] `web/e2e/explain.spec.ts` với `CPVIZ_AI_FAKE=1`; ca HTML ở `features/explain/__tests__/richText.test.ts`
- [x] T028 [US1] `compose.yml`: biến môi trường AI, mặc định fake khi không có khoá

**Điểm dừng:** US1 dùng được từ đầu tới cuối; chạy skill `verify-app`; mở PR.

## Giai đoạn 3: US3, phản hồi

- [x] T030 [US3] 👍 👎 Báo cáo trong `ExplainPanel.tsx`, gửi `POST /feedback` có `explanation_id`
- [x] T031 [US3] Chặn phiếu trùng theo trình duyệt (API) + test

## Giai đoạn 4: US2, giải thích đoạn bước

- [ ] T040 [US2] `step_from`/`step_to` + `scope` (`frame` | `frame_linked`) trong router; summarize theo đoạn
- [ ] T041 [US2] Tìm thành phần liên kết của một lần gọi hàm từ trace: đoạn bước ở hàm gọi từ lúc nhận giá trị trả về (hoặc biến bị sửa) tới khi dùng xong; test với ví dụ `check` / `binary_search`
- [ ] T042 [US2] Nút "Giải thích đoạn này" trong viewer với lựa chọn phạm vi, ẩn lựa chọn khi không có thành phần liên kết; e2e

## Giai đoạn 5: Bộ chấm và hoàn thiện

- [ ] T050 [P] Bộ bài `samples/lessons/` (~20 bài, kèm `.notes.md` không gửi cho model)
- [ ] T051 `tools/review_explanations.py`: chạy bộ bài, xuất bảng để chấm tay
- [ ] T052 Chủ dự án chấm theo SC-003; ghi kết quả và quyết định model vào `spec.md`
- [x] T053 Cập nhật `docs/feature-map.md` (L14), `docs/roadmap.md`, `docs/chay-thu.md`, `api/README.md`

## Phụ thuộc

T010 → T011 → T012 → (T013, T014, T015, T016 song song) → T020 → T021 → T022 → T023.
T024, T026 song song với phía API. T025 cần T022 + T024. Giai đoạn 3, 4 cần giai đoạn 2 xong.
