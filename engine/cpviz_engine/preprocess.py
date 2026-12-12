"""Chỉnh code C++ kiểu CP trước khi biên dịch để trace được, KHÔNG đổi số dòng.

Code hiển thị cho người dùng luôn là bản gốc; chỉ bản biên dịch được chỉnh:

- `#pragma GCC optimize(...)` / `#pragma GCC target(...)`: biến thành comment. Tối ưu
  hoá làm gdb không đọc được biến (`<optimized out>`) và nhảy dòng lộn xộn.
- `std::freopen(` -> `freopen(`: để macro trong PREAMBLE (trace_cpp.py) bắt được. Bài thi
  kiểu Themis/VNOI hay đọc/ghi file tên cố định (`freopen("BAI1.INP", "r", stdin)`);
  visualizer giữ nguyên stdin/stdout của nó thay vì mở file đó.
"""
import re

PRAGMA_RE = re.compile(r"^([ \t]*)#([ \t]*pragma[ \t]+GCC[ \t]+(?:optimize|target)\b.*)$", re.M)
STD_FREOPEN_RE = re.compile(r"\bstd\s*::\s*freopen\s*\(")


def prepare(code: str) -> tuple[str, list[str]]:
    """Trả về (code đã chỉnh, danh sách ghi chú tiếng Việt về những gì đã chỉnh)."""
    notes = []
    code2, n = PRAGMA_RE.subn(lambda m: f"{m.group(1)}// cpviz đã tắt: #{m.group(2)}", code)
    if n:
        notes.append(f"Đã tắt {n} dòng #pragma GCC optimize/target để trace đọc được biến.")
    code3, n = STD_FREOPEN_RE.subn("freopen(", code2)
    if re.search(r"\bfreopen\s*\(", code3):
        notes.append("freopen được bỏ qua: chương trình đọc input bạn nhập và in ra màn hình.")
    assert code3.count("\n") == code.count("\n")
    return code3, notes
