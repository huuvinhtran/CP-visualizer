# api: API + hàng đợi (bước 4 của lộ trình)

FastAPI nhận code từ trình duyệt, xếp hàng trong Postgres, giao cho worker qua HTTPS, kiểm tra
lại trace worker gửi về, lưu trace dạng gzip, phục vụ trạng thái (SSE), trace, link chia sẻ và
phản hồi. Thiết kế theo nghiên cứu `claude/gui-tech-research.md` (Project) và phạm vi MVP
`docs/mvp-scope.md`.

```
Trình duyệt ──HTTPS──► API (máy app, giữ bí mật) ◄──HTTPS── worker agent (máy riêng, chỉ giữ token)
                        │   │                                 └─ jail: g++ + gdb + engine + code người dùng
                        │   └─ Valkey: rate limit, pub/sub đánh thức (không bao giờ mở cho worker)
                        └─ Postgres: runs (kiêm hàng đợi), traces (gzip), shares, feedback, ...
```

```
api/
  cpviz_api/
    main.py            create_app(): lifespan, router, giới hạn body 256 KiB
    config.py          Settings.from_env(): mọi biến CPVIZ_* và giá trị mặc định
    models.py          bảng Postgres (SQLAlchemy Core); migration ở alembic/versions/
    runs.py            tạo lượt chạy: kiểm tra, cache, đi theo lượt đang chạy, rate limit
    queue.py           SQL hàng đợi: lease (SKIP LOCKED), heartbeat, reaper, chép kết quả
    results.py         nhận kết quả worker: trần giải nén, JSON chặt, phong bì, validate_trace
    shares.py          link chia sẻ + mã xoá
    routes_public.py   /api/v1/* (trình duyệt)
    routes_internal.py /internal/v1/* (worker, token Bearer)
    identity.py        cookie ẩn danh ký HMAC, IP thật, HMAC của IP (khoá xoay theo tháng)
    ratelimit.py       cửa sổ cố định INCR + EXPIRE trên Valkey, dự phòng trong bộ nhớ
    turnstile.py       Cloudflare Turnstile (tuỳ chọn)
    events.py          Valkey pub/sub: đánh thức SSE và long-poll lease
    engine_bridge.py   validate_trace, dấu vân tay engine, detect() trong tiến trình con
    maintenance.py     reaper + dọn dữ liệu hết hạn
    __main__.py        CLI quản trị
  alembic/             migration
  tests/               pytest (Postgres + Valkey thật), xem mục Test
  Dockerfile           ảnh API (dựng từ gốc repo)
  compose.dev.yml      chạy thử cả đường đi trên một máy dev
```

## Chạy trên máy

Cần Python ≥ 3.12 (production 3.14), PostgreSQL ≥ 16 (production 18), Valkey hoặc Redis.

```bash
python -m pip install -r api/requirements-dev.txt
export CPVIZ_DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5432/cpviz
export CPVIZ_VALKEY_URL=redis://127.0.0.1:6379/0
export CPVIZ_COOKIE_SECURE=0                        # http://localhost
cd api
python -m cpviz_api migrate
python -m cpviz_api worker-token create may-cua-toi  # in token một lần
uvicorn cpviz_api.main:app --port 8000

# terminal khác, quyền root, có g++ + gdb + libseccomp2:
cd sandbox
sudo CPVIZ_API_URL=http://127.0.0.1:8000 CPVIZ_ALLOW_HTTP=1 CPVIZ_WORKER_TOKEN=cpvw_... \
     python3 -m cpviz_sandbox agent

curl -s -X POST localhost:8000/api/v1/runs -H 'Content-Type: application/json' \
     -d '{"code": "#include <cstdio>\nint main(){int a,b;scanf(\"%d%d\",&a,&b);printf(\"%d\\n\",a+b);}", "stdin": "1 2"}'
```

Tài liệu OpenAPI tự sinh ở `/api/docs` (tắt khi `CPVIZ_ENV=production`).

## Endpoint công khai (`/api/v1`)

| Endpoint | Kết quả |
|---|---|
| `POST /runs` `{code, stdin, std?, turnstile_token?}` | **202** đã xếp hàng · **200** trúng cache (đã xong) · 413 code/input > 64 KiB · 422 dữ liệu sai · 429 vượt giới hạn (`Retry-After`) · 401 `session_required` / 403 `turnstile_*` (khi bật Turnstile) · 503 `busy` (hàng đợi ≥ 50, `Retry-After`) hoặc `read_only` |
| `GET /runs/{id}` | trạng thái, kết quả, nhãn kỹ thuật, `trace_url`; 404 nếu không có/đã hết hạn |
| `GET /runs/{id}/events` | SSE: sự kiện `queued` / `running` / `done` (data = như GET, không kèm code); sự kiện đầu luôn là trạng thái hiện tại; `timeout` sau 120 s thì hỏi định kỳ GET |
| `GET /runs/{id}/trace` | `trace.json` (định dạng v1), `Content-Encoding: gzip`, `ETag`, 304 |
| `POST /runs/{id}/share` | **201** `{slug, delete_token, url_path: "/vi/s/{slug}"}`; mã xoá **chỉ hiện một lần**; 409 nếu lượt chưa xong; 30 link/ngày/trình duyệt |
| `GET /shares/{slug}` | snapshot chỉ đọc `{slug, created_at, run}` (không lộ ID lượt chạy gốc); 404 chưa từng có · 410 đã xoá |
| `GET /shares/{slug}/trace` | trace của link (cache 1 giờ, không `immutable` vì link xoá được) |
| `DELETE /shares/{slug}` + header `X-Delete-Token` | 204 · 403 sai mã · 410 đã xoá · 404 không có |
| `POST /feedback` `{kind, run_id? / share_slug?, technique_id?, step?, explanation_id?, comment?}` | 201; `kind`: `label_wrong` (cần `technique_id`, lưu kèm code cho model v2), `ai_up`, `ai_down`, `ai_report`, `general` |
| `POST /runs/{id}/explain`, `POST /shares/{slug}/explain` `{language: "vi"\|"en"}` | SSE (bước 6): `paragraph` `{text}` từng đoạn đã kiểm trích dẫn, rồi `done` `{id, explanation, cited_lines, cited_lines_ok, model, language, cached}` hoặc `error` `{code, message}` (`ai_refused`, `ai_error`, `ai_empty`, `ai_too_large`, `ai_paused`). Trước khi stream: 401 `session_required` (cần cookie) · 404 · 409 `run_not_done` / `no_trace` · 422 · 429 `ai_quota` (lượt/ngày/trình duyệt) · 503 `ai_disabled` (không có khoá) hoặc `ai_paused` (hết ngân sách, `Retry-After` tới 0h UTC). Trúng cache thì trả `done` ngay, không tính lượt |
| `POST /session` `{turnstile_token}` | cấp cookie ẩn danh sau khi qua Turnstile |
| `GET /config` | giới hạn, chuẩn C++, `read_only`, `turnstile_site_key`, `engine_version`, `ai_enabled`, `ai_per_day` |
| `GET /health` | `{status, db, valkey, queue_depth, read_only}`; 503 nếu mất DB |

Lỗi luôn có dạng `{"error": {"code": "...", "message": "câu tiếng Việt", ...}}`. Frontend dịch
theo `code` (file ngôn ngữ, F13); `message` chỉ là dự phòng.

Người mở link sửa code và chạy lại: frontend gọi `POST /runs` như thường → lượt mới (thường trúng
cache nếu chưa sửa gì), rồi `POST /runs/{id}/share` → link mới. Link cũ không bao giờ đổi.

### Trạng thái một lượt chạy

`state`: `queued` → `running` → `done`. Lượt "đi theo" (trùng code + input với một lượt đang chạy)
giữ `queued` với `queue_position = 0` cho tới khi lượt dẫn xong. Khi `done`, `result.status`:

| `result.status` | Nghĩa | Có trace? | Cache? |
|---|---|---|---|
| `ok` | trace hợp lệ; kết quả chương trình ở `result.trace_status`: `finished`, `compile_error`, `runtime_error` (gồm SIGXFSZ = vượt giới hạn output), `timeout` (trace một phần + `stopped_line`), `step_limit`, `tracer_error` | có | chỉ `finished`, `compile_error`, `runtime_error`, `step_limit` |
| `memory_limit` | quá 1 GiB RAM | có thể có trace một phần | có |
| `timeout`, `cpu_limit`, `output_limit`, `runtime_error` | cả jail bị dừng trước khi có trace; `result.program_stdout` là phần output đã có | không | không |
| `invalid_trace` | trace hỏng hoặc bị làm giả (worker phát hiện hoặc API từ chối) | không | không |
| `engine_error`, `sandbox_error`, `rejected` | lỗi hệ thống (sandbox_error được thử lại tối đa 3 lần) | không | không |
| `lease_expired` | worker không trả lời sau 3 lần giao | không | không |

Các trường khác trong `result`: `error` (thông báo lỗi dịch/lỗi chạy), `exit_code`,
`stopped_line`, `steps`, `stdout_truncated`, `elapsed_s`, `notes` (những gì engine đã chỉnh
trong code, vd. bỏ `#pragma`), `line_counts_top` (`[[dòng, số bước], ...]`, gợi ý vòng lặp
không dừng). Mọi chuỗi (code, lỗi biên dịch, output, giá trị biến) là dữ liệu không tin cậy:
frontend chỉ hiển thị bằng text node.

## Endpoint worker (`/internal/v1`, `Authorization: Bearer cpvw_…`)

| Endpoint | Kết quả |
|---|---|
| `POST /lease` `{engine_version, toolchain, wait_s ≤ 25}` | 200 `{job_id, lease_token, lease_seconds, attempt, code, stdin, std, max_steps}` · 204 hết giờ chờ · 409 `engine_mismatch` (kèm `expected`) · 401 |
| `POST /jobs/{id}/heartbeat` + `X-Lease-Token` | 204 · 409 `lease_lost` |
| `PUT /jobs/{id}/result` + `X-Lease-Token`, `Content-Encoding: gzip` | 204 · 409 `lease_lost` · 413 quá 16 MiB nén / 17 MiB giải nén · 400 gzip hỏng |

Phong bì kết quả (phiên bản 1): `{version: 1, status, trace, trace_error, program_stdout,
engine_stderr, sandbox, toolchain}`, đúng các trường `run_trace_job` trả về
(`sandbox/README.md`). Agent: `sandbox/cpviz_sandbox/agent.py`.

## Cấu hình (biến môi trường)

| Biến | Mặc định | Ghi chú |
|---|---|---|
| `CPVIZ_ENV` | `development` | `production`: bắt buộc hai bí mật dưới, tắt `/api/docs` |
| `CPVIZ_DATABASE_URL` | `postgresql+asyncpg://postgres@127.0.0.1:5432/cpviz` | |
| `CPVIZ_VALKEY_URL` | `redis://127.0.0.1:6379/0` | Valkey nói giao thức Redis |
| `CPVIZ_COOKIE_SECRET` | (ngẫu nhiên khi dev) | ≥ 32 ký tự; đổi = mọi cookie cũ mất hiệu lực |
| `CPVIZ_IP_HASH_SECRET` | (ngẫu nhiên khi dev) | ≥ 32 ký tự; khoá HMAC của IP được suy ra từ nó theo từng tháng |
| `CPVIZ_COOKIE_SECURE` | `1` | đặt `0` khi chạy http://localhost |
| `CPVIZ_TRUSTED_PROXIES` | `127.0.0.1/32,::1/128` | địa chỉ/dải của Caddy; chỉ tin `X-Forwarded-For` từ đây |
| `CPVIZ_TRUST_CLOUDFLARE` | `0` | `1`: tin `CF-Connecting-IP` (chỉ khi bật proxy Cloudflare) |
| `CPVIZ_TURNSTILE_SECRET`, `CPVIZ_TURNSTILE_SITE_KEY` | trống = tắt | quyết định H5 còn mở |
| `CPVIZ_RUNS_PER_HOUR_BROWSER` / `_IP` / `_IP_HARD` | 30 / 120 / 600 | IP vượt 120: đòi Turnstile (nếu bật) thay vì chặn |
| `CPVIZ_SHARES_PER_DAY_BROWSER` | 30 | |
| `CPVIZ_MAX_QUEUE` | 50 | quá thì 503 `busy` |
| `CPVIZ_READ_ONLY` | `0` | ép chế độ chỉ xem (ngoài công tắc trong DB) |
| `CPVIZ_LEASE_SECONDS`, `CPVIZ_MAX_ATTEMPTS` | 60, 3 | |
| `CPVIZ_ENGINE_DIR` | `engine/cpviz_engine` của repo | ảnh Docker: `/app/engine/cpviz_engine` |
| `CPVIZ_TOOLCHAIN_ID` | `ubuntu24.04-gcc13` | nằm trong khoá cache: tăng khi đổi ảnh worker |
| `CPVIZ_DETECT_TIMEOUT_S` | 5 | nhận diện kỹ thuật quá hạn → `detection_status = "timeout"` |
| `CPVIZ_CORS_ORIGINS` | trống | chỉ cần khi frontend khác origin (mặc định Caddy phục vụ chung) |
| `CPVIZ_BACKGROUND` | `1` | reaper (5 s) + dọn dữ liệu (1 giờ) trong tiến trình API |
| `CPVIZ_ANTHROPIC_API_KEY` | trống | khoá Claude cho giải thích AI; trống và không bật `CPVIZ_AI_FAKE` thì tắt tính năng (503 `ai_disabled`) |
| `CPVIZ_AI_FAKE` | `0` | `1`: dùng bản giả lập khi không có khoá (dev, e2e); khoá thật luôn được ưu tiên |
| `CPVIZ_AI_MODEL`, `CPVIZ_AI_EFFORT` | `claude-haiku-5-5`, `medium` | |
| `CPVIZ_AI_DAILY_USD` | 2.0 | trần chi phí/ngày (UTC) đếm trên Valkey; chạm trần thì 503 `ai_paused` |
| `CPVIZ_AI_PER_BROWSER_DAILY` | 10 | số giải thích mới/ngày/trình duyệt (trúng cache không tính) |

## Vận hành

```bash
python -m cpviz_api migrate                      # trước khi khởi động bản mới
python -m cpviz_api worker-token create worker-eu-1
python -m cpviz_api worker-token list            # lần cuối thấy, engine, số việc, số kết quả bị từ chối
python -m cpviz_api worker-token revoke worker-eu-1
python -m cpviz_api read-only on                 # dừng nhận code mới ngay (xem vẫn được), không cần restart
python -m cpviz_api cleanup                      # chạy reaper + dọn dữ liệu một lần
python -m cpviz_api engine-version
```

- **Deploy engine mới:** cập nhật ảnh API và ảnh worker cùng commit. Trong lúc chỉ một bên đã
  đổi, worker nhận 409 `engine_mismatch` và chờ; lượt đang chờ không mất (reaper chuyển chúng
  sang engine mới). CI (`api.yml`, job `docker`) kiểm tra hai ảnh có cùng dấu vân tay.
- **Worker bị nghi bị chiếm:** `worker-token revoke`, dựng lại máy. Cột `invalid_results` tăng
  mỗi lần API từ chối kết quả của worker đó.
- **Valkey hỏng:** API vẫn chạy (rate limit dùng bộ đếm trong bộ nhớ của từng tiến trình, SSE
  và lease hỏi DB định kỳ); `/health` báo `valkey: false`.

## Bảo mật và dữ liệu

- Worker không bao giờ chạm Postgres/Valkey; token worker chỉ mở được lease/heartbeat/result của
  lượt nó đang giữ. API chỉ lưu SHA-256 của token worker, lease token và mã xoá.
- Kết quả worker: trần byte trước và sau giải nén, JSON chặt (không NaN/Infinity, không số
  nguyên ngoài ±(2^53 − 1)), phong bì có danh sách trường, `validate_trace` với code/input của
  API. Kiểm tra chạy trong thread, không chặn event loop.
- Nhận diện kỹ thuật chạy trong tiến trình con `python -I` có RLIMIT CPU/RAM và timeout.
- Postgres không lưu được ký tự NUL: chuỗi từ worker đi vào `result_meta`/`toolchain` được thay
  NUL bằng U+FFFD (trace gzip giữ nguyên byte 0); code/input/phản hồi chứa NUL → 422.
- Không có định danh nào gửi sang bên thứ ba ngoài token Turnstile (nếu bật, không kèm IP).
- Thời hạn: lượt không chia sẻ 7 ngày; HMAC của IP 30 ngày (khoá đổi mỗi tháng); link ≥ 12 tháng
  từ lần mở cuối (xoá sau 400 ngày không mở), xoá link cuối thì xoá luôn code + input; bia mộ
  link đã xoá 400 ngày; phản hồi "nhãn sai" giữ lâu dài kèm code (model v2).

## Quyết định trong bước này

- **Hàng đợi = Postgres `SKIP LOCKED`** (quyết định H3, theo gợi ý nghiên cứu): một bản sao lưu,
  cùng transaction với run, tải 1–3 việc/giây. Valkey chỉ làm rate limit và tín hiệu đánh thức.
- **Turnstile tuỳ chọn** (H5 còn mở): mã đã có, bật bằng một biến môi trường.
- **Phiên bản engine = dấu vân tay nội dung** (`engine/cpviz_engine/version.py`).
- **Lượt trùng đi theo lượt đang chạy**: cả lớp bấm Chạy cùng một ví dụ chỉ tốn một lượt worker.
- **Không dùng `--proxy-headers` của uvicorn**: API tự xử lý IP thật với danh sách proxy tin cậy.
- **detect() được gia cố** (engine) và vẫn chạy trong tiến trình con.

## Test

```bash
python -m pytest api/tests api/cpviz_api/explain/tests -m "not sandbox"   # 117 bài: Postgres + Valkey thật, worker và AI giả
sudo -E python -m pytest api/tests -m sandbox            # 2 bài: uvicorn + agent + jail + g++/gdb thật
```

Biến: `CPVIZ_TEST_DATABASE_URL` (mặc định `.../cpviz_test`, bị xoá và tạo lại),
`CPVIZ_TEST_VALKEY_URL` (mặc định db 15, bị `FLUSHDB`). Thiếu dịch vụ thì bỏ qua, trừ khi
`CPVIZ_TEST_REQUIRE_SERVICES=1` (CI đặt). CI: `.github/workflows/api.yml`.

## Còn lại

- Bước 6 còn: giải thích một đoạn bước / hàm (US2) và bộ câu hỏi chuẩn để chấm chất lượng (T050–T053).
- Bước 7: compose production (Caddy `flush_interval -1` cho SSE, Postgres/Valkey chỉ `expose`),
  đặt `CPVIZ_TRUSTED_PROXIES` theo mạng Docker, sao lưu `pg_dump`.
- Đo p50/p95 thời gian tới bước đầu trên máy thật (điều kiện mở beta: p50 ≤ 5 s, p95 ≤ 15 s).
- Hành vi SSE khi đi qua proxy Cloudflare chưa kiểm chứng (polling `GET /runs/{id}` là dự phòng).
