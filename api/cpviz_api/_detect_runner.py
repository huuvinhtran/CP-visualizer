"""Chạy detect() của engine trong tiến trình con (python -I, có rlimit).

    python3 -I _detect_runner.py <thư mục chứa cpviz_engine> <giây CPU> <MiB RAM>  < code

In JSON kết quả ra stdout. Không dùng biến môi trường hay sys.path của tiến trình cha.
"""
import json
import resource
import sys


def main() -> int:
    engine_parent, cpu_s, mem_mb = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s + 1))
    mem = mem_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    sys.path.insert(0, engine_parent)
    from cpviz_engine.detect_techniques import detect  # noqa: E402  (không chạy trace_cpp)

    code = sys.stdin.buffer.read(1024 * 1024).decode("utf-8")
    json.dump(detect(code), sys.stdout, ensure_ascii=False, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
