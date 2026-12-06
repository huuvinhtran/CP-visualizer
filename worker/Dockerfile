# Worker chạy code người dùng: g++ + gdb + sandbox (namespace, cgroup, seccomp).
#
# Dựng (từ gốc repo):   docker build -f worker/Dockerfile -t cpviz-worker .
# Tự kiểm tra:          docker run --rm --privileged --cgroupns=private cpviz-worker check
# Trace một file:       docker run --rm --privileged --cgroupns=private -v "$PWD/samples:/in:ro" \
#                           cpviz-worker trace /in/segment_tree.cpp --input /in/segment_tree.in
#
# Vì sao --privileged: mỗi job cần tạo namespace, mount và cgroup riêng (giống Judge0 chạy
# isolate). Hàng rào chính là jail bên trong; vì vậy hãy chạy container này trên MÁY RIÊNG
# không giữ bí mật nào (không có khoá DB, khoá API LLM), chỉ được nói chuyện với hàng đợi.
#
# CHƯA chạy thử Docker trên máy dựng bản này (không có Docker daemon); jail và toàn bộ test
# đã chạy trực tiếp trên Linux bằng root.

FROM ubuntu:24.04

RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ gdb python3 libseccomp2 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/cpviz
COPY sandbox/cpviz_sandbox ./cpviz_sandbox
COPY sandbox/smoke_engine ./smoke_engine
# Khi ghép engine thật (bước 2):
#   COPY engine/ ./engine
#   ENV CPVIZ_ENGINE_DIR=/opt/cpviz/engine CPVIZ_ENGINE_ENTRY=trace_cpp.py

ENV PYTHONPATH=/opt/cpviz \
    PYTHONDONTWRITEBYTECODE=1 \
    CPVIZ_BOOTSTRAP_CGROUP=1 \
    CPVIZ_REQUIRE_CGROUP=1

ENTRYPOINT ["python3", "-m", "cpviz_sandbox"]
CMD ["check"]
