"""Thêm package cpviz_engine vào sys.path.

Trong repo, engine nằm ở <gốc repo>/engine/cpviz_engine. Trong gói .skill (tạo bằng
tools/package_skill.py) thư mục cpviz_engine được chép cạnh file này.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _engine_root():
    if os.path.isdir(os.path.join(HERE, "cpviz_engine")):
        return HERE
    d = HERE
    for _ in range(6):
        d = os.path.dirname(d)
        if os.path.isdir(os.path.join(d, "engine", "cpviz_engine")):
            return os.path.join(d, "engine")
    raise ImportError("Không tìm thấy cpviz_engine: chạy trong repo CP-visualizer "
                      "hoặc dùng gói .skill tạo bằng tools/package_skill.py")


ROOT = _engine_root()
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
