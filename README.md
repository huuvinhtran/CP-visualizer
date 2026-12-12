# CP-visualizer

Ứng dụng giúp người học lập trình thi đấu hiểu code chạy thế nào: người dùng gửi code C++
và input, app chạy thật từng bước, vẽ cấu trúc dữ liệu theo ý nghĩa thuật toán (cây, rừng,
đồ thị, bảng DP), và chỉ ra các kỹ thuật được dùng trong code kèm giải thích tiếng Việt.

## Cấu trúc repo

```
sandbox/      chạy code người dùng an toàn: jail (namespace, cgroup, seccomp) + gdb trace
worker/       Dockerfile của worker
docs/         lộ trình và thiết kế
.github/      CI: test sandbox trên GitHub Actions
```

Lộ trình 8 bước và trạng thái từng bước: [`docs/roadmap.md`](docs/roadmap.md).
Thiết kế và kết quả test sandbox: [`sandbox/README.md`](sandbox/README.md).

## Chạy thử nhanh

Cần Linux, quyền root, `g++`, `gdb`, `python3` ≥ 3.12, `libseccomp2`.

```bash
cd sandbox
sudo python3 -m pytest tests -v          # 20 bài test
sudo python3 -m cpviz_sandbox check      # trace một bài mẫu trong sandbox
```

## Quy ước commit

Mỗi thay đổi là một commit có message mô tả rõ làm gì và vì sao, theo dạng
`loại(phạm vi): tóm tắt` (`feat`, `fix`, `test`, `docs`, `build`, `ci`, `chore`).
