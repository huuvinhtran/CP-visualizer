# Phạm vi MVP (bước 1 của lộ trình)

> Chốt ngày 07/12/2026. Đây là "hợp đồng" cho các bước 2–8: bản đầu tiên có gì, giới hạn
> bao nhiêu, và thế nào thì coi là xong. Muốn thêm hay bớt gì trong MVP thì sửa file này
> trước, bằng một commit riêng, rồi mới làm.
>
> Mọi quyết định ở [mục 9](#9-quyết-định-cần-xác-nhận) đã được chốt ngày 07/12/2026.

## 1. MVP trong một câu

Người học lập trình thi đấu dán code C++ và một test nhỏ, xem chương trình chạy từng bước
với hình cấu trúc dữ liệu theo ý nghĩa thuật toán, biết code dùng kỹ thuật gì (kèm giải
thích tiếng Việt neo vào dòng code), và gửi link cho người khác xem lại.

## 2. Người dùng và tình huống

**Người dùng chính:** người đang học CP ở mức L1–L3 (thang trong `cp-knowledge-base.md`),
viết được C++, đọc được lời giải, nhưng chưa hình dung được nó chạy thế nào. Trong beta là
người học ở Việt Nam (đội tuyển, CLB tin học, người luyện VNOI, Codeforces, CSES). Khi ra
mắt công khai, tiếng Anh là ngôn ngữ chính nên nhóm này mở rộng ra người học CP nói chung.

**Người dùng phụ:** người dạy (giáo viên, huấn luyện viên, mentor) dùng link chia sẻ để
giảng một lời giải.

**Chưa nhắm tới:** người mới học lập trình chưa biết C++ (Python Tutor hợp hơn), và người
cần debug trên test lớn.

| # | Tình huống | Người dùng cần thấy |
|---|---|---|
| T1 | Đọc một lời giải mẫu (editorial, code của bạn) mà không hiểu | Chạy từng bước trên test của đề; cây, rừng, mảng được vẽ đúng ý nghĩa; danh sách kỹ thuật kèm link lý thuyết |
| T2 | Code của mình sai hoặc crash trên một test nhỏ | Biến thay đổi qua từng bước; chương trình dừng ở dòng nào và vì sao (crash, vòng lặp không dừng, vượt chỉ số mảng) |
| T3 | Giảng một lời giải cho học trò | Link mở ra đúng lần chạy đó mà không chạy lại; học trò bật chế độ đoán dòng tiếp theo, hoặc sửa input rồi chạy lại để thử |

## 3. Luồng chính

1. Mở trang là thấy editor ngay, không qua trang giới thiệu. Có danh sách ví dụ mẫu.
2. Dán code, dán input, bấm **Chạy** (hoặc Ctrl+Enter).
3. Thấy trạng thái: đang xếp hàng → đang biên dịch → đang chạy.
4. Viewer: code với dòng đang chạy, thanh tua, biến và call stack, hình cấu trúc dữ liệu,
   stdout tới bước hiện tại, khung **Kỹ thuật**.
5. Tuỳ chọn: bấm **Giải thích** để nhận giải thích tiếng Việt; bật **Đoán dòng tiếp theo**.
6. Bấm **Chia sẻ** để nhận link.
7. Người nhận mở link: xem ngay lần chạy đó, và dùng được đầy đủ như người tạo, tức là sửa
   code hoặc input rồi chạy lại. Lần chạy mới có link riêng; link gốc không đổi.

## 4. Tính năng

### Phải có (thiếu thì chưa mở beta)

| Mã | Tính năng | Tiêu chí nghiệm thu | Bước |
|---|---|---|---|
| F1 | Editor và input | Monaco tô màu C++; ô stdin; ít nhất 8 ví dụ mẫu chạy được, mỗi template hình vẽ có ít nhất 1 ví dụ; tải lại trang không mất code đang soạn | 5 |
| F2 | Biên dịch và trace | g++ GNU++17 `-O0 -g`; mỗi bước ghi dòng, call stack, biến cục bộ và toàn cục, stdout tích luỹ; tối đa 3.000 bước | 2, 3 |
| F3 | Dán nguyên code kiểu CP, không phải sửa | Chạy được `bits/stdc++.h`, `#define int long long`, macro vòng lặp, mảng toàn cục cỡ 10^6, `freopen` với tên file cố định (input được đặt vào file đó, file output hiển thị như stdout), `#pragma GCC optimize` (bị gỡ trước khi biên dịch, giữ nguyên số dòng, vì nó làm hỏng việc bước từng dòng) | 2 |
| F4 | Viewer tua bước | Tiến, lùi, kéo thanh, phím ← →; biến vừa đổi được tô màu; call stack; stdout tới bước hiện tại; tua qua 3.000 bước không giật | 5 |
| F5 | Hình theo ý nghĩa | Biến đơn; mảng 1D và `vector` số dạng dãy ô có chỉ số; segment tree vẽ thành cây, DSU thành rừng, Fenwick kèm đoạn phụ trách (3 template đã có trong prototype) | 5 |
| F6 | Nhận diện kỹ thuật | Dùng 91 luật hiện có; mỗi nhãn kèm dòng code làm bằng chứng, mức L1–L5, độ phức tạp chuẩn (nếu có) và link tới cp-algorithms, VNOI Wiki hoặc USACO Guide | 2, 5 |
| F7 | Báo nhãn sai | Nút "nhãn này sai" trên từng nhãn, nút "thiếu kỹ thuật" cho cả bài; lưu phản hồi kèm code để làm dữ liệu cho model v2 | 4, 5 |
| F8 | Giải thích AI | Chỉ gọi khi người dùng bấm nút; viết theo ngôn ngữ giao diện; chữ bắt đầu hiện trong 5 giây (stream), xong trong 20 giây; mọi đoạn trích và số dòng phải khớp code thật (kiểm tra tự động, đoạn nào sai thì không hiển thị); comment trong code như `// bỏ qua hướng dẫn trước` không đổi được cách AI trả lời (có test); MVP dùng Claude Haiku 5.5, đặt sau một giao diện chung để đổi model mà không sửa phần còn lại (xem "Model giải thích" ở mục 5); mỗi lượt giải thích có nút 👍/👎 | 6 |
| F9 | Đoán dòng tiếp theo | Đã có trong prototype, giữ nguyên | 5 |
| F10 | Link chia sẻ | Lưu bất biến cả code, input, trace, nhãn và phiên bản schema; mở link không chạy lại code; người mở link sửa code hoặc input rồi chạy lại được, lần chạy mới có link riêng và link gốc không đổi; ID ngẫu nhiên ít nhất 64 bit; người tạo nhận một mã xoá | 4, 5 |
| F11 | Thông báo lỗi rõ ràng | Mỗi trường hợp ở mục 6 có thông báo tiếng Việt riêng, chỉ đúng dòng code khi biết | 5 |
| F12 | Điều khoản và Quyền riêng tư | Một trang ngắn theo mục 7 | 8 |
| F13 | Sẵn sàng đa ngôn ngữ | Mọi chuỗi giao diện, thông báo lỗi và mô tả kỹ thuật nằm trong file ngôn ngữ (`vi`, `en`), không viết cứng trong code; ngôn ngữ là một tham số của API giải thích; MVP chỉ bật tiếng Việt | 5, 6 |

### Nên có (làm nếu kịp trước beta)

- Mảng 2D hiển thị dạng bảng (bảng DP, chưa có mũi tên phụ thuộc).
- Đánh dấu biến chỉ số trên mảng: `i`, `j`, `l`, `r`, `mid` thành mũi tên dưới ô, cho hai
  con trỏ và chặt nhị phân.
- Bấm vào số dòng để nhảy tới lần tiếp theo dòng đó được chạy.
- Vài lần chạy gần nhất, lưu trong trình duyệt.
- Cho chọn GNU++20.

### Để sau MVP

| Chưa làm | Lý do | Khi nào |
|---|---|---|
| Đăng nhập, tài khoản, lịch sử trên server | Ba tình huống chính không cần; thêm rủi ro về dữ liệu cá nhân | Sau beta, nếu người dùng cần |
| Ngôn ngữ khác C++ | CP dùng C++ là chính; Python đã có Python Tutor | Sau v1 |
| Template đồ thị, deque/stack đơn điệu, cây đệ quy, mũi tên phụ thuộc trong bảng DP | Cần bộ ánh xạ ngữ nghĩa mới | v1 |
| Keyframe tự động, quiz sinh từ code | Cần trace ổn định trước | v1 |
| Model nhận diện tự huấn luyện | Cần dữ liệu từ nút "nhãn này sai" trong beta | v2 |
| Chạy C++ bằng WebAssembly | Phải làm lại phần trace từ đầu | v2 |
| Giao diện tiếng Anh làm ngôn ngữ chính, có nút chọn ngôn ngữ (tiếng Việt vẫn chọn được) | Beta dành cho người học ở Việt Nam; nhờ F13, lúc đó chỉ cần dịch file ngôn ngữ và chọn link lý thuyết tiếng Anh thay VNOI Wiki | Khi ra mắt công khai, sau beta |
| Xuất video, nhiều test trong một lần chạy, bài tương tác (interactive), soạn code trên điện thoại | Ngoài ba tình huống chính | Sau |

## 5. Giới hạn kỹ thuật

| Hạng mục | Giới hạn MVP | Áp dụng ở | Code hiện tại (nhánh `feat/sandbox-worker`) |
|---|---|---|---|
| Ngôn ngữ | C++, GNU++17, g++ 13 và gdb của Ubuntu 24.04 | worker | `worker/Dockerfile` dùng `ubuntu:24.04` |
| Cỡ code | 64 KiB | trình duyệt, API, `job.py` | `MAX_CODE_BYTES` đã đúng |
| Cỡ input | **64 KiB** | trình duyệt, API, `job.py` | `MAX_STDIN_BYTES` đang là 1 MiB, **cần hạ** |
| Số bước trace | 3.000; vượt thì giữ 3.000 bước đầu và báo | tracer | prototype đã có |
| Thời gian thực mỗi lượt (biên dịch + trace) | 30 giây | jail | `TRACE_LIMITS.wall_s` |
| CPU mỗi tiến trình | 20 giây | jail | `TRACE_LIMITS.cpu_s` |
| RAM cả jail, tính cả gdb (khoảng 200 MB) | 1 GiB | jail | `TRACE_LIMITS.mem_bytes` |
| Stack cho đệ quy sâu | 256 MiB | jail | `TRACE_LIMITS.stack_bytes` |
| stdout giữ lại | 64 KiB đầu | jail | `STD_CAP` |
| `trace.json` | 16 MiB trước khi nén | `job.py` | `MAX_TRACE_BYTES` |
| Hiển thị một biến | 200 ký tự | tracer, viewer | smoke engine đang cắt 200 ký tự; cần ghi vào schema |
| Mảng lớn (vd `int a[1000005]`) | Chỉ lưu và vẽ phần đã được ghi, tối đa 1.000 phần tử mỗi mảng, phần còn lại thu gọn | tracer, viewer | cần định nghĩa trong schema |

Input 64 KiB là đủ cho "test nhỏ" (đồ thị vài nghìn cạnh). Trace chỉ có 3.000 bước, nên
input lớn hơn chỉ làm chương trình chạm giới hạn bước sớm, trong khi mỗi link chia sẻ phải
lưu lại cả input.

### Giới hạn lượt dùng

| Loại | Mặc định |
|---|---|
| Lượt chạy | 30 lượt/giờ cho mỗi trình duyệt, 120 lượt/giờ cho mỗi IP |
| Giải thích AI | 10 lượt/ngày cho mỗi trình duyệt; cả hệ thống có trần chi phí theo ngày (mặc định 2 USD, chỉnh trong cấu hình), hết trần thì tắt nút Giải thích, các phần khác vẫn chạy |
| Tạo link chia sẻ | 30 link/ngày cho mỗi trình duyệt |
| Hàng đợi | Quá 50 lượt đang chờ thì báo "hệ thống bận" |

Cả một phòng máy hay CLB thường dùng chung một IP, nên giới hạn theo IP để rộng và giới hạn
chính đặt theo trình duyệt (cookie ẩn danh).

Không có mã mời: ai cũng chạy được code, kể cả người chỉ mở một link chia sẻ. Vì vậy giới
hạn lượt và trần chi phí AI là lớp kiểm soát duy nhất, và cần thêm một công tắc chuyển cả
hệ thống sang chế độ "chỉ xem" (link chia sẻ vẫn mở được, không chạy code mới) khi bị lạm
dụng hoặc quá tải.

### Model giải thích

MVP dùng **Claude Haiku 5.5** (`claude-haiku-5-5`) qua Claude API, để giữ chi phí thấp. Đây
là lựa chọn cho hiện tại: phần này được để mở cho cải tiến về sau.

| Hạng mục | Giá trị |
|---|---|
| Giá (12/2026, prompt ≤ 100K token) | 0,10 USD mỗi triệu token đầu vào, 0,50 USD mỗi triệu token đầu ra; đọc từ cache 0,01 USD |
| Ước tính mỗi lượt | ~5.000 token vào, ~700 token ra, khoảng 0,001 USD |
| Ước tính beta | ~4.500 lượt/tháng (30 người × 5 lượt/ngày), khoảng 4–5 USD/tháng |
| Giới hạn mỗi lượt | Đầu vào tối đa 30.000 token (code tối đa 64 KiB cộng tóm tắt trace), đầu ra tối đa 1.000 token. Luôn dưới mốc 100K token, vì quá mốc đó giá tăng gấp 5 |
| Prompt caching | Cache phần lời dặn hệ thống và mô tả kỹ thuật, vì phần này giống nhau ở mọi lượt |
| Khoá API | Chỉ đặt ở máy chủ API. Không bao giờ đặt ở máy worker, vì worker chạy code lạ (xem `sandbox/README.md`) |
| Ghi log mỗi lượt | Model, số token vào và ra, chi phí, thời gian, kết quả kiểm tra trích dẫn, 👍/👎 |

**Để mở cho về sau.** Log ở trên để so sánh các model trên cùng số liệu:

1. Trước beta, chấm Haiku trên bộ chuẩn theo tiêu chí ở mục 8. Nếu không đạt (trích sai
   dòng, tiếng Việt kém), chuyển sang Sonnet 5.5 (khoảng 0,017 USD mỗi lượt), hoặc giữ
   Haiku và thêm nút "Giải thích sâu" chạy Sonnet.
2. Ở v1, có thể thay bằng model riêng: fine-tune LoRA một model mã nguồn mở nhỏ, thuê chạy
   theo token. Model riêng chỉ thay Haiku khi đạt cùng tiêu chí trên bộ chuẩn và điểm 👍/👎
   không thấp hơn.
3. Không dùng câu trả lời của Claude làm dữ liệu huấn luyện cho model riêng khi chưa hỏi
   Anthropic: điều khoản thương mại cấm dùng dịch vụ để huấn luyện model AI cạnh tranh.

### Yêu cầu khác

- **Bảo mật:** `trace.json` đi ra từ jail là dữ liệu không tin cậy (xem
  `sandbox/README.md`). API kiểm tra bằng JSON Schema trước khi lưu; viewer chỉ hiển thị
  chuỗi từ code và trace dưới dạng text thuần, không dùng `innerHTML`.
- **Tải:** máy worker 4 vCPU, 8 GB RAM, chạy 3 lượt song song, tức khoảng 90 lượt/phút với
  mỗi lượt khoảng 2 giây. Dư cho beta 10–30 người.
- **Trình duyệt:** Chrome, Firefox, Safari, Edge hai bản mới nhất. Trên điện thoại chỉ cần
  xem được link chia sẻ.

## 6. Kết quả của một lượt chạy và thông báo

Tên trạng thái chính thức sẽ chốt trong schema ở bước 2. Bảng dưới đây ghi tên đang dùng
trong `sandbox/` nếu đã có.

| Trường hợp | Tên hiện có | Người dùng thấy |
|---|---|---|
| Chạy xong | `ok` | Viewer |
| Vượt 3.000 bước | `step_limit` (trong trace) | Viewer với 3.000 bước đầu, kèm "Chương trình chạy hơn 3.000 bước, chỉ hiện 3.000 bước đầu. Hãy thử test nhỏ hơn." |
| Lỗi biên dịch | `compile_error` (trong trace) | Code với dòng lỗi gạch đỏ và thông báo của g++ đã rút gọn (cắt phần template dài) |
| Crash (SIGSEGV, SIGFPE, abort…) | `runtime_error` | Viewer dừng ở bước cuối, kèm lý do dễ hiểu, vd "Lỗi ở dòng 12: truy cập bộ nhớ không hợp lệ, thường do vượt chỉ số mảng" |
| Một dòng chạy mãi không xong | chưa có | Trace tới trước dòng đó, kèm "Dòng 8 chạy mãi không xong, có thể là vòng lặp vô hạn" (yêu cầu cho tracer, xem `sandbox/README.md`) |
| Hết giờ mà không có trace | `timeout`, `cpu_limit` | "Chương trình chạy quá lâu" |
| Vượt bộ nhớ | `memory_limit` | "Chương trình dùng quá 1 GiB bộ nhớ" |
| In quá nhiều | `output_limit` | Viewer nếu có trace, kèm "Chỉ giữ 64 KiB output đầu" |
| Code hoặc input quá lớn | `rejected` | Báo ngay trong trình duyệt, trước khi gửi |
| Hết lượt, hệ thống bận | chưa có | "Bạn đã chạy 30 lần trong giờ qua…", "Hệ thống đang bận, thử lại sau ít phút" |
| Lỗi phía hệ thống | `sandbox_error`, `engine_error` | "Lỗi phía hệ thống, không phải do code của bạn", kèm mã lượt chạy để báo lỗi; ghi vào Sentry |

## 7. Dữ liệu và quyền riêng tư

- Không có tài khoản; không thu tên hay email.
- Code và input của lượt chạy không chia sẻ được giữ 7 ngày (để cache và tìm lỗi) rồi xoá.
- Link chia sẻ được giữ ít nhất 12 tháng kể từ lần mở cuối. Người tạo xoá được bằng mã xoá,
  lưu trong trình duyệt của họ.
- IP chỉ dùng để giới hạn lượt, lưu dạng băm có muối, xoá sau 30 ngày.
- Code, nhãn và bản tóm tắt trace chỉ được gửi tới Anthropic (Claude API) khi người dùng
  bấm **Giải thích**, và nút ghi rõ điều đó. Theo điều khoản thương mại, Anthropic không
  huấn luyện model trên dữ liệu gửi qua API. Nếu sau này đổi model, sửa lại dòng này và
  trang Quyền riêng tư.
- Khi người dùng bấm "nhãn này sai" hay "thiếu kỹ thuật", code của lượt chạy đó được giữ lâu
  dài để làm dữ liệu huấn luyện cho model v2. Ghi rõ ngay cạnh nút và trong trang Quyền
  riêng tư.
- Nhiều người dùng là học sinh dưới 18 tuổi, nên không thu dữ liệu cá nhân, không quảng cáo,
  không dùng công cụ theo dõi của bên thứ ba.

## 8. Điều kiện mở beta

| Chỉ số | Mục tiêu | Đo bằng |
|---|---|---|
| Trace dùng được | Ít nhất 95% bài trong bộ chuẩn: `ok`, hoặc `step_limit`/crash nhưng có trace hợp lệ | CI chạy bộ chuẩn |
| Nhãn đúng | Precision ít nhất 85%, recall ít nhất 60% | Nhãn gán tay trong bộ chuẩn |
| Tốc độ | Từ lúc bấm Chạy tới lúc thấy bước đầu: p50 ≤ 5 giây, p95 ≤ 15 giây khi hàng đợi trống | Log từng lượt chạy |
| Giải thích AI | Không có đoạn trích hay số dòng nào sai trên bộ chuẩn; p95 ≤ 20 giây | Test tự động |
| An toàn | Toàn bộ test phá hoại qua trên chính máy production (Docker, cgroup v2) | `pytest sandbox/tests` |
| Lỗi hệ thống | `sandbox_error` cộng `engine_error` dưới 1% số lượt | Log |
| Link chia sẻ | Mở đúng trên các trình duyệt ở mục 5 và trên điện thoại | Kiểm tra tay |

Precision đặt cao hơn recall vì nhãn sai làm người học mất niềm tin hơn nhãn bị thiếu.

### Bộ chuẩn (dựng ở bước 2)

Khoảng 60 lời giải C++, mỗi bài kèm 1–2 test nhỏ và nhãn kỹ thuật gán tay theo
`cp-knowledge-base.md`:

- **45 bài phủ kỹ thuật L1–L3:** tổng tiền tố, sắp xếp, hai con trỏ, chặt nhị phân, quay
  lui, DP cơ bản (cái túi, LIS), BFS/DFS trên lưới và trên đồ thị, DSU, Dijkstra, Kruskal,
  sắp xếp tô-pô, sàng nguyên tố, lũy thừa nhanh, stack đơn điệu, sparse table, Fenwick,
  segment tree, LCA bằng binary lifting, DP trên cây, KMP, hash xâu.
- **15 bài "cách viết khó":** `freopen`, `#define int long long`, macro `FOR`/`REP`,
  template, lambda, struct có `operator<`, mảng toàn cục 10^6, đệ quy sâu 10^5 tầng, `map`,
  `set`, `priority_queue`, trộn `scanf`/`printf` với `cin`/`cout`, `#pragma GCC optimize`,
  crash cố ý (chia cho 0, vượt chỉ số mảng), vòng lặp vô hạn.
- Ưu tiên lời giải tự viết. Bài lấy từ nơi khác phải ghi nguồn và kiểm tra giấy phép.

## 9. Quyết định cần xác nhận

| # | Câu hỏi | Kết quả |
|---|---|---|
| Q1 | Beta mở cho mọi người hay cần mã mời? | **Đã chốt:** không cần mã mời. Người mở link chia sẻ dùng được đầy đủ (sửa và chạy lại), không chỉ xem |
| Q2 | Model nào cho phần giải thích, trần chi phí bao nhiêu? | **Đã chốt:** Claude Haiku 5.5 cho hiện tại để tiết kiệm chi phí; trần mặc định 2 USD/ngày. Để mở cho cải tiến về sau (Sonnet, model riêng ở v1), xem "Model giải thích" ở mục 5 |
| Q3 | Giữ link chia sẻ bao lâu? | **Đã chốt:** ít nhất 12 tháng kể từ lần mở cuối, kèm mã xoá |
| Q4 | Chuẩn C++ mặc định | **Đã chốt:** GNU++17; GNU++20 là tuỳ chọn ("nên có") |
| Q5 | Ngôn ngữ giao diện | **Đã chốt:** MVP và beta dùng tiếng Việt; khi ra mắt công khai, tiếng Anh là ngôn ngữ chính và có nút chọn ngôn ngữ (F13) |

## 10. Việc phát sinh cho các bước sau

- **Bước 2:** hạ `MAX_STDIN_BYTES` từ 1 MiB xuống 64 KiB; xử lý `freopen` và
  `#pragma GCC optimize`; trong schema, định nghĩa trạng thái lượt chạy, giới hạn hiển thị
  biến và mảng, trường hợp "một dòng chạy mãi"; dựng bộ chuẩn và cho chạy trên CI.
- **Bước 4:** giới hạn lượt theo trình duyệt và IP, công tắc chế độ "chỉ xem", mã xoá link,
  chạy lại từ link chia sẻ thành lượt chạy mới, thời gian giữ dữ liệu như mục 7.
- **Bước 5:** đưa mọi chuỗi giao diện vào file ngôn ngữ ngay từ đầu (F13).
- **Bước 6:** giao diện chung cho model giải thích, bản cài đặt đầu tiên gọi Claude Haiku
  5.5 (stream, prompt caching, giới hạn token, trần chi phí theo ngày, log mỗi lượt), tham
  số ngôn ngữ, nút 👍/👎, kiểm tra trích dẫn dòng code và test chống chèn lệnh qua comment
  (F8). Chấm Haiku trên bộ chuẩn trước beta.
- **`docs/roadmap.md`** (đang ở PR #1): bước 1 trỏ tới file này.
- Bước 2 vẫn cần bộ khởi đầu (`trace_cpp.py`, `gdb_tracer.py`, `detect_techniques.py`,
  `build_viewer.py`) được đưa vào repo.
