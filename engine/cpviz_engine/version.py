"""Phiên bản engine dạng dấu vân tay nội dung (chỉ thư viện chuẩn).

API dùng nó trong khoá cache (cùng code + input + chuẩn C++ + engine → cùng trace) và khi
giao việc: worker gửi dấu vân tay của engine nó đang chạy, API chỉ giao lượt chạy được tạo
với đúng dấu vân tay đó. Nhờ vậy không cần ai nhớ tăng số phiên bản bằng tay: sửa bất kỳ
file .py/.json nào của engine là khoá cache đổi, trace cũ không bị dùng nhầm.

    from cpviz_engine.version import engine_fingerprint
    engine_fingerprint()                       # engine của chính package này
    engine_fingerprint("/opt/cpviz/engine")    # engine ở thư mục khác (worker, nạp theo đường dẫn)
"""
from __future__ import annotations

import hashlib
import os

FINGERPRINT_LEN = 16


def engine_fingerprint(engine_dir: str | None = None) -> str:
    """16 ký tự hex: SHA-256 của (đường dẫn tương đối, nội dung) mọi file .py/.json.

    Bỏ qua __pycache__; đổi CRLF thành LF để bản checkout trên Windows cho cùng kết quả.
    """
    root = os.path.abspath(engine_dir or os.path.dirname(os.path.abspath(__file__)))
    h = hashlib.sha256(b"cpviz-engine-v1\0")
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__" and not d.startswith("."))
        for name in sorted(filenames):
            if not name.endswith((".py", ".json")):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            with open(path, "rb") as f:
                data = f.read().replace(b"\r\n", b"\n")
            h.update(rel.encode() + b"\0" + str(len(data)).encode() + b"\0" + data)
    return h.hexdigest()[:FINGERPRINT_LEN]


if __name__ == "__main__":
    import sys
    print(engine_fingerprint(sys.argv[1] if len(sys.argv) > 1 else None))
