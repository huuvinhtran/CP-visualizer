# API + hàng đợi (bước 4). Dựng từ GỐC repo (cần engine/cpviz_engine):
#
#   docker build -f api/Dockerfile -t cpviz-api .
#   docker run --rm -e CPVIZ_DATABASE_URL=... cpviz-api python -m cpviz_api migrate
#   docker run -d -p 8000:8000 --env-file api.env cpviz-api
#
# Máy này giữ bí mật (khoá DB, CPVIZ_COOKIE_SECRET, CPVIZ_IP_HASH_SECRET, khoá API
# Claude CPVIZ_ANTHROPIC_API_KEY) nên KHÔNG chạy code người dùng: việc đó thuộc máy worker (worker/Dockerfile), nói
# chuyện với API qua HTTPS bằng token worker.
#
# IP thật: không dùng --proxy-headers của uvicorn; API tự đọc X-Forwarded-For chỉ khi kết nối
# đến từ CPVIZ_TRUSTED_PROXIES (đặt bằng địa chỉ/dải mạng của Caddy) để không ai giả được IP.
FROM python:3.14-slim AS api

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY api/requirements.txt api/requirements.txt
RUN pip install -r api/requirements.txt

# engine: kiểm tra trace, dấu vân tay, nhận diện kỹ thuật (tiến trình con). Cùng bản với worker.
COPY engine/cpviz_engine engine/cpviz_engine
COPY api/cpviz_api api/cpviz_api
COPY api/alembic api/alembic
COPY api/alembic.ini api/alembic.ini

ENV CPVIZ_ENGINE_DIR=/app/engine/cpviz_engine \
    PYTHONPATH=/app/api \
    CPVIZ_ENV=production

RUN useradd --system --uid 10001 --home /nonexistent --shell /usr/sbin/nologin cpviz
USER cpviz
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"
CMD ["uvicorn", "cpviz_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "30"]
