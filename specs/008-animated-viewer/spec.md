# Spec: Hoạt ảnh tương tác cho trình xem trace

**Yêu cầu của chủ dự án (13/12/2026):** tìm hiểu các UI tương tác có hoạt ảnh trong video thuật
toán và trong các online judge, rồi áp dụng vào visualizer, vẫn theo 3 skill UI (unslop,
hallmark, design-taste-frontend). Kết quả tìm hiểu: `research.md`.

## Vì sao

Hiện mỗi bước chỉ đổi màu tức thì: hai ô đổi chỗ thì người học phải tự so hai mảng để biết cái gì
đi đâu, con trỏ `i` nhảy cóc, phần tử ra khỏi hàng đợi BFS làm cả hàng đổi màu vàng. Nghiên cứu
(Heer & Robertson 2007) cho thấy chuyển cảnh có hoạt ảnh giúp theo dõi đối tượng tốt hơn chuyển
cảnh tức thì, với điều kiện người học điều khiển được nhịp (Tversky 2002), đúng thứ app đã có.

## Câu chuyện người dùng

1. **US1, theo dõi được giá trị đi đâu.** Đi từng bước (←/→, nút, F10/F11) hoặc bấm Chạy: hai ô
   đổi chỗ thì giá trị trượt sang chỗ nhau; giá trị chép từ ô khác trượt từ ô nguồn; ô vừa ghi
   có giá trị mới trượt lên; nhãn con trỏ (`i`, `j`, `lo`, `hi`, `mid`…) trượt theo ô.
2. **US2, thấy hàng đợi và ngăn xếp chuyển động.** `queue`/`deque`: phần tử bị lấy ra ở đầu thì
   các phần tử còn lại trượt lên, phần tử mới vào cuối hiện ra; chỉ phần tử mới được tô vàng.
3. **US3, thấy dòng đang chạy di chuyển.** Vạch dòng hiện tại (kèm mũi tên đỏ) trượt từ dòng cũ
   sang dòng mới như con trỏ lệnh của debugger; nhảy xa thì đổi ngay.
4. **US4, thấy cấu trúc thay đổi.** Cây DSU: khi hợp nhất, các nút trượt tới chỗ mới và cạnh đi
   theo; nút segment tree/Fenwick vừa đổi được tô dần. Gọi hàm thì frame mới trượt vào đầu call stack.
5. **US5, biết bước này làm gì.** Dòng "Bước này" dưới thanh tua liệt kê thay đổi của bước, lấy
   từ trace thật: gọi hàm (kèm đối số), ra khỏi hàm, đổi chỗ, ghi biến/ô (cũ → mới), in ra.
   Trình đọc màn hình đọc kèm khi đi từng bước.
6. **US6, chờ chạy như trên online judge.** Trong lúc chờ: danh sách giai đoạn Gửi code, Xếp hàng
   (còn N lượt), Biên dịch và chạy từng bước, Tải kết quả; giai đoạn xong có dấu tích, giai đoạn
   đang làm có vòng quay, kèm thời gian đã chờ.
7. **US7, phản hồi khi bấm.** Nút lún nhẹ khi bấm; tab trên điện thoại có thanh chỉ báo trượt.

## Tiêu chí nghiệm thu

1. Hoạt ảnh chỉ chạy khi bước đổi đúng 1 và do đi từng bước hoặc tự chạy; kéo thanh tua, gõ số
   bước, Home/End, ±10 bước: đổi ngay, không hoạt ảnh.
2. Thời lượng ≤ 420 ms (`--dur-long`), khi tự chạy nhanh thì ngắn lại để không dài hơn 60% nhịp
   bước. Giữ phím ←/→ (hai bước cách nhau dưới 90 ms) thì đổi ngay, không hoạt ảnh. Chỉ animate
   `transform`, `opacity` và màu.
3. `prefers-reduced-motion: reduce`: không có hoạt ảnh nào được tạo (kiểm bằng e2e), nội dung vẫn đủ.
4. Không hiện giá trị nào không có trong trace (không tween số).
5. Dòng "Bước này" đúng với trace trên các ví dụ có sẵn (test đơn vị cho phần tính toán).
6. 46 e2e cũ vẫn qua; thêm e2e cho hoạt ảnh đổi chỗ, reduced motion, dòng "Bước này".
7. Quét Hallmark `sloplint --scope app`: 0 FAIL ở tầng Floor.
