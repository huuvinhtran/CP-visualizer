"""cpviz_api: API + hàng đợi của CP Visualizer (bước 4 của lộ trình).

    from cpviz_api.main import create_app
    app = create_app()          # cấu hình đọc từ biến môi trường CPVIZ_* (config.py)

Ranh giới tin cậy là API: worker (máy chạy code người dùng) chỉ nói chuyện với API qua
HTTPS bằng token thu hồi được, không bao giờ chạm Postgres hay Valkey; mọi thứ worker gửi
về được kiểm tra lại ở đây.
"""
__version__ = "0.1.0"
