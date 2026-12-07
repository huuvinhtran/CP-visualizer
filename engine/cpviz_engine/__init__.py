"""cpviz_engine — lõi của CP Visualizer: chạy code C++ dưới gdb để lấy trace, và nhận diện
kỹ thuật CP trong code.

    from cpviz_engine import trace, detect
    t = trace(code, stdin)     # dict theo định dạng trace (xem engine/README.md)
    d = detect(code)           # {"techniques": [...], "complexity": {...}}

`trace` chạy code thật: trên server chỉ được gọi bên trong sandbox (sandbox/), nơi
`trace_cpp.py` là điểm vào: `python3 trace_cpp.py main.cpp --input input.txt --out trace.json`.
Chỉ dùng thư viện chuẩn Python.
"""
from .detect_techniques import detect
from .trace_cpp import trace_code as trace
from .trace_cpp import trace_file

__all__ = ["trace", "trace_file", "detect"]
