# Spec: Giao diện theo chuẩn một app công cụ

**Yêu cầu của chủ dự án (13/12/2026):** cải thiện lại UI cho đúng quy chuẩn của một app, dựa trên
các skill thiết kế (unslop, design-taste-frontend, hallmark). Đây là app công cụ, không phải trang
giới thiệu, nên làm theo hướng của unslop: giữ nguyên tính năng và bố cục, sửa từng lớp
(khoảng cách, màu, icon, chữ, kiểu chữ, bố cục, chi tiết, hình, chuyển động).

## Hướng thiết kế

- **Sản phẩm:** chạy thật một lời giải C++ kiểu thi lập trình rồi phát lại từng bước, cho người học CP.
- **Tính cách:** chính xác, kiên nhẫn, chăm học.
- **Thế giới:** trình gỡ lỗi và trang vở ô ly nơi ta dò mảng bằng tay.
- **Điểm nhấn màu:** chỉ trong phần trace: dòng đang chạy, ô vừa đổi (vàng), cây segment tree / rừng DSU.
  Phần khung (header, panel, nút) giữ xám trung tính.
- **Chữ ký:** vạch xanh 3px bên trái đánh dấu chỗ đang chạy, dùng nhất quán ở dòng code, frame trên
  cùng của call stack và bản xem trước ở màn hình đầu; phím tắt hiện thành keycap.

## Tiêu chí nghiệm thu

1. Không còn ký tự Unicode/emoji làm icon (⏮ ◀ ▶ ⏭ ⏸ ⚑ « » ➜ ‹ ›): thay bằng một bộ icon (lucide), 16px, nét 1.75.
2. Một thang khoảng cách bội số 4px; nút và ô chọn cao 32px, bo 8px; panel bo 12px.
3. Một dải xám trung tính, ba vai trò chữ (chính, phụ, mờ), một màu nhấn (xanh cobalt của logo).
4. Tiêu đề panel viết thường kiểu câu, không VIẾT HOA giãn chữ; nhãn mức kỹ thuật L1–L5 thành thẻ chữ
   mono trung tính thay cho năm màu.
5. Font tự host (IBM Plex Sans + IBM Plex Mono, có tiếng Việt), không gọi CDN ngoài: CSP `font-src 'self'` giữ nguyên.
6. Màn hình đầu có bản xem trước nhỏ của trình xem (dòng đang chạy + mảng có ô vừa đổi).
7. Trình xem: khung kết quả đủ rộng (≥ 880px) thì code và hình chia hai cột; hẹp hơn thì code thấp
   lại để hình cấu trúc dữ liệu lọt vào màn hình đầu.
8. Toàn bộ e2e (`web/e2e/`, 46 test) và test đơn vị vẫn qua trên stack Docker thật.

## Ngoài phạm vi

Chế độ tối, đổi luồng người dùng, đổi nội dung chữ ngoài các chỗ có icon hoặc chữ in hoa để nhấn mạnh.
