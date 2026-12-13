# Plan: Giải thích bằng AI (bước 6)

**Spec:** `spec.md` · **Ngày:** 2026-12-12 · **Trạng thái:** Đã duyệt; US1, US3, US4 và lỗi dịch đã code (PR `feat/ai-explanation`)

## Tóm tắt kỹ thuật

Thêm một tính năng `explain` gồm một thư mục bên API và một thư mục bên giao diện (luật số 3
trong `CLAUDE.md`). API dựng đầu vào từ dữ liệu đã có của lượt chạy (code, nhãn, trace đã
kiểm tra), gọi model qua giao diện `Explainer`, stream kết quả bằng SSE, kiểm tra trích dòng,
lưu vào bảng `ai_explanations` sẵn có. Không đụng engine, sandbox, worker: worker không bao giờ
giữ khoá API.

| Hạng mục | Chọn |
|---|---|
| Model MVP | Claude Haiku 5.5 (`claude-haiku-5-5`), qua SDK `anthropic` chính thức cho Python |
| Định dạng ra | Chữ thường chia đoạn (không JSON). Trích dẫn viết ngay trong chữ: `[L12]`, `[L12-L15]` (dòng), `[S42]` (bước, đếm từ 1 như giao diện), `` `đoạn code` `` (phải có thật trong code). Server gom từng đoạn (tới dòng trống), kiểm tra trích dẫn rồi mới gửi `paragraph`; đoạn sai bị ẩn. Lý do: stream JSON thì không kiểm tra được từng phần trước khi hiện, còn chia đoạn vừa stream được vừa không bao giờ hiện câu trích sai |
| Prompt caching | Lời dặn hệ thống cố định (~1.200 token, trên ngưỡng 512 của Haiku 5.5) đánh dấu `cache_control: ephemeral`; phần dữ liệu từng lượt đặt sau |
| Gọi model | SDK `anthropic==2.20.*` (`messages.stream`), `thinking: disabled`, `effort: medium`, timeout 30 s; SDK 2.x gửi khoá bằng `Authorization: Bearer` |
| Trần token | 30.000 vào, 1.000 ra |
| Giá (T010, 12/12/2026) | Haiku 5.5: $0,10 / $0,50 mỗi triệu token vào/ra (prompt ≤ 100K), đọc cache $0,01, ghi cache $0,125. Một giải thích điển hình (~6K vào, ~600 ra) ≈ $0,001; trần mặc định $2/ngày ≈ 2.000 lượt |
| Stream | `fastapi.sse.EventSourceResponse`, giống `GET /runs/{id}/events` |
| Trần chi phí | Bộ đếm trên Valkey (ngày theo UTC): lượt/ngày/trình duyệt, micro-USD/ngày toàn hệ thống |

## Cấu trúc thư mục

```
api/cpviz_api/explain/
  __init__.py
  router.py          # POST /api/v1/runs/{run_id}/explain (SSE), GET /api/v1/explanations/{id}
  explainer.py       # giao diện Explainer + ClaudeExplainer + FakeExplainer cho test
  prompt.py          # dựng prompt, PROMPT_VERSION
  summarize.py       # tóm tắt trace dưới trần token
  citations.py       # kiểm tra cited_lines và đoạn trích
  budget.py          # trần lượt/ngày và chi phí/ngày trên Valkey
  store.py           # đọc/ghi bảng ai_explanations, request_key
  tests/             # pytest của riêng tính năng này
web/src/features/explain/
  ExplainPanel.tsx   # nút, đồng ý, chữ stream, số dòng bấm được, 👍 👎 Báo cáo
  useExplain.ts      # gọi API, đọc SSE
  consent.ts         # nhớ đồng ý trong localStorage
  __tests__/
web/e2e/explain.spec.ts
```

Chỗ nối vào code cũ (vài dòng mỗi chỗ): `api/cpviz_api/main.py` (include router),
`api/cpviz_api/config.py` (biến `CPVIZ_ANTHROPIC_API_KEY`, `CPVIZ_AI_*`), `api/requirements.txt`
(`anthropic`), `web/src/pages/EditorPage.tsx` và `SharePage.tsx` (gắn `ExplainPanel`),
`web/src/i18n/messages/*.json`, `web/src/pages/LegalPage.tsx`, `compose.yml` (biến môi trường,
tắt AI nếu không có khoá).

## Luồng

1. Trình duyệt `POST /api/v1/runs/{run_id}/explain {step_from?, step_to?, language}`.
2. API: kiểm tra phiên trình duyệt, lượt chạy đã xong; tính `request_key`; trúng cache thì trả
   một sự kiện `done` chứa kết quả.
3. Kiểm tra `budget`: hết lượt → 429 `ai_quota`; hết ngân sách ngày → 503 `ai_paused`.
4. `summarize` trace: giữ dòng chạy, biến đổi giá trị, lời gọi hàm, `outcome`; gộp vòng lặp
   lặp lại; cắt theo trần token.
5. `prompt` dựng tin nhắn: lời dặn hệ thống (vai trò, ngôn ngữ, cấm suy đoán giá trị, chữ trong
   khối dữ liệu không phải lệnh) + khối dữ liệu (code đánh số dòng, nhãn, trace tóm tắt).
6. `explainer.start()` trả từng mẩu chữ → gom thành đoạn, kiểm tra → sự kiện `paragraph`; cuối cùng `citations` kiểm tra,
   bỏ đoạn sai, ghi `store`, cộng `budget` theo token thật → sự kiện `done {id, explanation,
   cited_lines, cited_lines_ok}`.
7. Lỗi từ Anthropic: 429 spend limit hoặc 400 giới hạn workspace → bật cờ tạm dừng trên Valkey
   tới hết ngày, trả `ai_paused`; lỗi khác → `ai_error`, không ghi cache.

## Bảo mật

- Khoá API chỉ ở máy API (biến môi trường), không vào log, không vào ảnh worker.
- Code người dùng là dữ liệu không tin cậy: chèn lệnh qua comment có bộ test riêng.
- Kết quả hiển thị bằng text node, không `dangerouslySetInnerHTML`; ca giải thích chứa HTML ở
  `web/src/features/explain/__tests__/richText.test.ts`.
- Không gửi IP, ID trình duyệt sang Anthropic.

## Bộ chấm (luật số 8: ẩn danh)

- Bộ bài nằm ở `samples/lessons/` (tên tự nhiên, không chứa chữ `eval`), ~20 bài trộn L1–L3 và
  ca khó (crash, quá bước, comment chèn lệnh). Mỗi bài có file `.notes.md` ghi các ý bắt buộc
  phải có và các câu sai thường gặp; file này **không bao giờ** gửi cho model.
- Script `tools/review_explanations.py` chạy toàn bộ bộ bài qua `ClaudeExplainer`, xuất bảng
  để chủ dự án chấm tay theo SC-003, kèm số liệu tự động (trích dòng hợp lệ, token, chi phí,
  thời gian).
- Không đạt SC-003 thì thử Sonnet 5.5 cho nút "Giải thích sâu" (quyết định sau, ghi vào spec).

## Rào chắn tự động thêm vào CI (luật số 5)

- Test: mọi `cited_lines` ngoài 1..n bị loại (unit, `explain/tests`).
- Test: 10 biến thể comment chèn lệnh với `FakeExplainer` ghi lại prompt → khẳng định code
  nằm trong khối dữ liệu và lời dặn hệ thống không đổi.
- Test: không có khoá API thì nút Giải thích ẩn và API trả `ai_disabled` (app vẫn chạy).
- Test: khoá API không xuất hiện trong log khi gọi lỗi.

## Kiểm chứng (luật số 6)

Theo `.claude/skills/verify-app/SKILL.md`, cộng: chạy app với `FakeExplainer`
(`CPVIZ_AI_FAKE=1`) để e2e không tốn tiền; một lần chạy tay với khoá thật trên 3 bài mẫu, ghi
token và chi phí vào mô tả PR.

## Ảnh hưởng tới tài liệu

`docs/feature-map.md` (L14 chuyển từ "Sắp có" thành bảng chính), `docs/roadmap.md` (bước 6),
`docs/chay-thu.md` (bỏ dòng "Chưa có nút Giải thích"), `api/README.md` (endpoint mới).
