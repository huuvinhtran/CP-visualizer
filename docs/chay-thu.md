# Chạy thử toàn bộ app trên máy của bạn

Một lệnh dựng và chạy đủ 5 phần: Postgres, Valkey, API, worker (chạy code trong jail) và
giao diện web. Đã chạy thử trọn vẹn ngày 12/12/2026 trên Linux (Docker 29).

## 1. Cài Docker

- **Windows:** cài [Docker Desktop](https://www.docker.com/products/docker-desktop/), bật
  "Use the WSL 2 based engine" (mặc định). Mở Docker Desktop và chờ biểu tượng cá voi báo
  "Engine running".
- **macOS:** cài Docker Desktop (chọn bản Apple Silicon hoặc Intel đúng máy).
- **Linux (Ubuntu):** `sudo apt install docker.io docker-compose-v2` rồi
  `sudo usermod -aG docker $USER` và đăng nhập lại.

Kiểm tra: mở Terminal (Windows: PowerShell) và gõ `docker compose version`.

## 2. Lấy code

```bash
git clone https://github.com/huuvinhtran/CP-visualizer.git
cd CP-visualizer
```

Đã có repo rồi thì `git pull` để lấy bản mới nhất.

## 3. Chạy

```bash
docker compose up -d --build
```

Lần đầu mất khoảng 3–8 phút (tải ảnh Postgres, Ubuntu + g++ + gdb, Node để dựng giao diện).
Các lần sau chỉ vài giây. Xong thì mở trình duyệt:

**http://localhost:8080**

Chọn một ví dụ ở menu "Ví dụ…" rồi bấm **▶ Chạy** (hoặc Ctrl+Enter). Kết quả hiện ở bên
phải sau 1–3 giây.

## 4. Dùng app

- **Đi từng bước:** ←/→, hoặc các nút ⏮ −10 ◀ ▶ +10 ⏭. Space để tự chạy, −/+ đổi tốc độ.
- **Hai mũi tên ở code:** xanh = dòng vừa chạy, đỏ = dòng sắp chạy.
- **Bấm một dòng code:** chạy tới lần kế tiếp dòng đó được thực thi.
- **Gõ số bước** vào ô "Bước" rồi Enter để nhảy thẳng tới.
- **F10** bước qua (không đi vào hàm con), **Shift+F11** ra khỏi hàm hiện tại.
- **‹ › cạnh tên biến** (rê chuột vào dòng biến; điện thoại luôn hiện): nhảy tới lần biến đó đổi giá trị trước/sau.
- **Vạch nhỏ dưới thanh tua:** các lần gọi hàm.
- **Đoán dòng tiếp theo:** bật ô này, rồi bấm vào dòng bạn nghĩ sẽ chạy tiếp; app chấm điểm.
- **Nhãn kỹ thuật** ở trên cùng: rê chuột để tô các dòng làm bằng chứng; bấm ⚑ nếu nhãn sai.
- **Chia sẻ:** tạo link chỉ đọc + mã xoá (chỉ hiện một lần). Ai mở link đều sửa và chạy lại
  được (tạo bản mới, link cũ không đổi).
- Nút « ở góc editor thu gọn editor để trình xem rộng hơn; nút "Mở lại editor" để hiện lại.
- **English** ở cuối trang: đổi giao diện sang tiếng Anh.

Segment tree, DSU, Fenwick được vẽ thành cây/rừng khi app nhận diện được kỹ thuật; mảng 2
chiều (`dp[i][j]`, lưới `char g[n][m]`) hiện thành bảng.

## 5. Dừng, xem log, làm lại từ đầu

```bash
docker compose ps                  # trạng thái các phần (api phải "healthy")
docker compose logs -f api worker  # xem log (Ctrl+C để thoát)
docker compose down                # dừng, giữ dữ liệu (link chia sẻ...)
docker compose down -v             # dừng và XOÁ hết dữ liệu
```

## Khi gặp lỗi

| Hiện tượng | Cách xử lý |
|---|---|
| Trang báo "Máy chủ API chưa chạy" | Chờ 10–20 giây sau `up`, rồi tải lại. Xem `docker compose ps`: `api` phải là `healthy`. |
| Bấm Chạy mà đứng mãi ở "Đang xếp hàng" | Worker chưa chạy: `docker compose logs worker`. Khởi động lại: `docker compose restart worker`. |
| Log worker có lỗi về cgroup / namespace | Worker cần chế độ `privileged` (đã đặt trong `compose.yml`). Trên Docker Desktop hãy cập nhật bản mới nhất; trên Linux cần kernel có cgroup v2 hoặc v1 đầy đủ. Báo lại log để mình sửa. |
| Cổng 8080 hoặc 8000 đã bị dùng | Sửa `127.0.0.1:8080:80` trong `compose.yml` thành cổng khác, vd. `127.0.0.1:9090:80`, rồi mở http://localhost:9090. |
| Muốn xem API trực tiếp | http://localhost:8000/api/docs (tài liệu OpenAPI). |

## Ghi chú

- Cấu hình này chỉ để thử trên máy mình: bí mật là giá trị dev, worker chạy chung máy với
  API, chỉ mở cổng cho `localhost`. Bản thật (bước 7) đặt worker trên máy riêng và dùng HTTPS.
- Mỗi lần `up`, bước `setup` tạo bảng (nếu chưa có) và cấp một token mới cho worker.
- Giới hạn số lượt chạy được nới (1.000 lượt/giờ) để bạn thử thoải mái; bản thật là 30 lượt/giờ.
- Nút **✨ Giải thích** (bước 6): khi không đặt khoá Claude, API dùng **bản giả lập** trả một
  câu cố định, không gọi mạng và không tốn tiền, đủ để thử giao diện. Muốn dùng AI thật, tạo
  khoá ở Claude Console (đặt spend limit cho workspace trước), rồi chạy
  `CPVIZ_ANTHROPIC_API_KEY=sk-ant-... docker compose up -d`. Khoá chỉ nằm ở container `api`,
  không bao giờ tới trình duyệt hay worker.

## Chạy giao diện ở chế độ phát triển (không bắt buộc)

Khi sửa code giao diện, chạy API/worker bằng Docker như trên rồi:

```bash
cd web
npm install
npm run dev        # http://localhost:5173, tự tải lại khi sửa code; /api chuyển tới cổng 8000
```
