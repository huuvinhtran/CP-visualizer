# Worker chạy code người dùng: g++ + gdb + sandbox (namespace, cgroup, seccomp).
#
# Dựng (từ gốc repo):   docker build -f worker/Dockerfile --target worker -t cpviz-worker .
# Tự kiểm tra:          docker run --rm --privileged --cgroupns=private cpviz-worker check
# Trace một file:       docker run --rm --privileged --cgroupns=private -v "$PWD/samples:/in:ro" \
#                           cpviz-worker trace /in/segment_tree.cpp --input /in/segment_tree.in
# Nhận việc từ API (bước 4; máy này chỉ giữ token worker, không giữ khoá DB/AI):
#                       docker run -d --privileged --cgroupns=private --stop-timeout 45 \
#                           -e CPVIZ_API_URL=https://api.<tên miền> -e CPVIZ_WORKER_TOKEN=cpvw_... \
#                           cpviz-worker agent
#                       (token tạo trên máy API: python -m cpviz_api worker-token create <tên>)
# Chạy bài test phá hoại bên trong container:
#                       docker build -f worker/Dockerfile --target test -t cpviz-worker-test .
#                       docker run --rm --privileged --cgroupns=private cpviz-worker-test
#
# Vì sao --privileged: mỗi job cần tạo namespace, mount và cgroup riêng (giống Judge0 chạy
# isolate). Hàng rào chính là jail bên trong; vì vậy hãy chạy container này trên MÁY RIÊNG
# không giữ bí mật nào (không có khoá DB, khoá API LLM), chỉ được nói chuyện với hàng đợi.
#
# Đã chạy thử (07/12/2026): `check` và 20/20 bài test qua trong container --privileged
# --cgroupns=private trên máy cgroup v1; CI (.github/workflows/sandbox.yml, job `docker`)
# dựng đúng file này và chạy lại trên runner cgroup v2.

FROM ubuntu:24.04 AS worker

RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ gdb python3 libseccomp2 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/cpviz
COPY sandbox/cpviz_sandbox ./cpviz_sandbox
COPY sandbox/smoke_engine ./smoke_engine
# Engine thật (bước 2): gắn chỉ đọc vào jail ở /engine cho mỗi job.
COPY engine/cpviz_engine ./engine

ENV CPVIZ_ENGINE_DIR=/opt/cpviz/engine \
    CPVIZ_ENGINE_ENTRY=trace_cpp.py \
    PYTHONPATH=/opt/cpviz \
    PYTHONDONTWRITEBYTECODE=1 \
    CPVIZ_BOOTSTRAP_CGROUP=1 \
    CPVIZ_REQUIRE_CGROUP=1

ENTRYPOINT ["python3", "-m", "cpviz_sandbox"]
CMD ["check"]

# Ảnh chỉ dùng để test: thêm pytest + bộ chương trình phá hoại. Không deploy ảnh này.
FROM worker AS test
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3-pytest \
 && rm -rf /var/lib/apt/lists/*
COPY sandbox/tests ./tests
# Trên cgroup v2 phải dời tiến trình của container ra khỏi cgroup gốc trước (luật "không
# có tiến trình ở nút trong"), nếu không jail không bật được giới hạn RAM/tiến trình.
ENTRYPOINT ["sh", "-c", "python3 -c 'from cpviz_sandbox.jail import bootstrap_cgroup_v2; bootstrap_cgroup_v2()' && exec python3 -m pytest -p no:cacheprovider tests -v \"$@\"", "--"]
CMD []
