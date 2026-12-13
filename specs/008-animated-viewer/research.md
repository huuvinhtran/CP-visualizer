# Research: hoạt ảnh tương tác trong visualizer và online judge

Ngày 13/12/2026. Mục tiêu: tìm những kiểu hoạt ảnh và tương tác đã được chứng minh có ích,
rồi chọn cái hợp với app (trace thật từ C++, người học CP).

## 1. Visualizer và video thuật toán

| Nguồn | Làm gì | Mang về app |
|---|---|---|
| VisuAlgo | Thanh điều khiển kiểu trình phát (lùi/tiến một khung, ±7 khung, về đầu/cuối, chạy/dừng, tốc độ −/+), phím Space và mũi tên; bảng "status" nói bước này làm gì và bảng "codetrace" tô dòng mã giả; e-Lecture có câu hỏi xen giữa ([visualgo.net/sorting](https://visualgo.net/sorting)) | App đã có thanh điều khiển và phím tắt giống vậy. Thiếu bảng status: thêm **dòng "Bước này"** nói thay đổi của bước |
| The Sound of Sorting (video "15 sorting algorithms") | Mỗi lần đọc/ghi một phần tử, cột đó đổi màu một bước; đổi chỗ thì hai cột đổi màu và tráo giá trị; con trỏ/chỉ số có màu riêng; đếm số phép so sánh và truy cập ([panthema.net](https://panthema.net/2013/sound-of-sorting)) | Ô vừa ghi được tô (đã có màu vàng); **đổi chỗ thì hai giá trị trượt sang chỗ nhau**; **nhãn con trỏ i, j trượt theo ô** |
| CrossCode (nghiên cứu, 2023) | Ghi giá trị mới thì giá trị hiện dần; giá trị chép từ chỗ khác thì **di chuyển vào chỗ mới kèm vệt**; người dùng nói hoạt ảnh giúp "giữ được vị trí" trong lúc chạy ([arXiv 2304.03445](https://arxiv.org/html/2304.03445v2)) | Giá trị chép từ ô khác trong cùng mảng (kiểu `a[j+1] = a[j]`) trượt từ ô nguồn sang |
| Python Tutor | Frame hiện ra khi gọi hàm, mũi tên từ con trỏ tới đối tượng ([SIGCSE 2013](https://pg.ucsd.edu/publications/Online-Python-Tutor-web-based-program-visualization_SIGCSE-2013.pdf)) | **Frame mới trượt vào** đầu call stack khi gọi hàm |

## 2. Online judge

| Nguồn | Làm gì | Mang về app |
|---|---|---|
| Kattis | Bài nộp đi qua các giai đoạn New, Waiting for Compile, Compiling, Waiting for Run, Running, Final Judgement, trang bài nộp hiện giai đoạn hiện tại ([Kattis team guide](https://2021.nwerc.eu/files/kattis-team-guide.pdf)) | **Màn hình chờ dạng các giai đoạn**: Gửi code, Xếp hàng, Biên dịch và chạy, Tải kết quả |
| Codeforces | Trạng thái "Running on test N" tự cập nhật vài giây một lần rồi đổi thành kết quả ([blog 76724](https://codeforces.com/blog/entry/76724)) | Giai đoạn đang chạy kèm thời gian chờ đang tăng, cập nhật tại chỗ, không tải lại trang |
| omegaUp | Dòng bài nộp đổi từ biểu tượng "judging" đang quay sang AC xanh, đẩy qua WebSocket ([omegaUp realtime](https://omegaup.github.io/documentation/en/features/realtime)) | App đã đẩy trạng thái qua SSE; giai đoạn xong thì đổi sang dấu tích tại chỗ |
| DMOJ / VNOJ | Trang bài nộp và danh sách bài nộp tự cập nhật trực tiếp ([DMOJ](https://awesome.ecosyste.ms/projects/github.com%2FDMOJ%2Fonline-judge)) | Như trên |

## 3. Nghiên cứu về khi nào hoạt ảnh có ích

- **Tversky, Morrison, Bétrancourt (2002)**: hoạt ảnh chỉ giúp khi đủ chậm và rõ để thấy được
  thay đổi (nguyên tắc nắm bắt), khớp với khái niệm cần dạy (nguyên tắc tương đẳng), và người
  học **điều khiển được** (dừng, chạy lại, tự đi từng bước). Phần lớn lợi ích được báo cáo đến từ
  tương tác và dự đoán chứ không phải từ chuyển động ([bài báo](https://hci.stanford.edu/courses/cs448b/papers/Tversky_AnimationFacilitate_IJHCS02.pdf)).
- **Heer, Robertson (2007)**: chuyển cảnh có hoạt ảnh giúp theo dõi đối tượng tốt hơn hẳn chuyển
  cảnh tức thì; nguyên tắc: giữ đúng đối tượng xuyên suốt, chuyển động đơn giản, chỉ animate
  khi hai trạng thái có chung một chiều dữ liệu, "dài vừa đủ, không hơn" ([bài báo](https://homes.cs.washington.edu/~jheer/files/2007-AnimatedTrans-InfoVis.pdf)).
- Hundhausen và cs. (2002), Naps và cs. (engagement taxonomy) đã có trong `docs/research-report.md`:
  mức tương tác quan trọng hơn hình đẹp. Chế độ "Đoán dòng tiếp theo" là phần quan trọng nhất,
  hoạt ảnh phải phục vụ nó (khi đoán sai, vạch dòng trượt tới dòng đúng).

## 4. Ràng buộc từ 3 skill UI

| Skill | Quy định áp dụng |
|---|---|
| unslop | Chỉ giữ chuyển động giải thích điều gì đó; bỏ vòng lặp vô cớ, `transition-all`, phóng to khi rê chuột; chỉ animate transform, opacity, màu; một đường cong, vài thời lượng |
| hallmark | App screen: chuyển động là trạng thái, không trang trí, chỉ `--dur-micro` 120 ms và `--dur-short` 220 ms; mọi hoạt ảnh có bản thay cho `prefers-reduced-motion`; không chấm trạng thái trang trí, không chuỗi meta nối bằng dấu chấm giữa, không thẻ lồng trong thẻ; màu và font đi qua token ở `:root`; `overflow-x: clip`; khung nội dung có trần và căn giữa; chạy `sloplint` |
| design-taste-frontend | Nút đổi nền khi rê và lún 1 px, thu .985 khi bấm (90 ms); thanh chỉ báo tab trượt bằng transform; vòng focus không có chuyển động; dưới reduced motion mọi thứ đứng yên và không gì bị ẩn |

## 5. Những gì KHÔNG làm, và vì sao

- **Không tween số qua các giá trị trung gian** (đếm 10, 11, … 17): trace thật là nguồn sự thật
  (`CLAUDE.md`, quyết định 1); số trung gian chưa từng có trong chương trình sẽ đánh lừa người học.
  Giá trị mới hiện thẳng (trượt lên nhẹ), không đếm.
- Không hoạt ảnh khi kéo thanh tua, gõ số bước hay nhảy xa: thay đổi quá lớn để theo dõi
  (Heer & Robertson), và tốn khung hình (`docs/gui-tech-research.md`).
- Không confetti, không rung khi đoán sai, không hiệu ứng "AC" ăn mừng: trang trí, ba skill đều cấm.
- Không dùng thư viện hoạt ảnh (Motion, GSAP): Web Animations API và CSS transition đủ dùng,
  không thêm dependency.
