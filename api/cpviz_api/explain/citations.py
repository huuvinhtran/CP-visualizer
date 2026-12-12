"""Kiểm tra mọi trích dẫn trong lời giải thích khớp code và trace thật.

Model trích dòng bằng [L12] hoặc [L12-L15], trích bước bằng [S42] (đếm từ 1 như giao diện), trích code bằng `...`.
Đoạn nào có trích dẫn sai thì bị bỏ, không hiển thị (docs/mvp-scope.md, F8).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

LINE_RE = re.compile(r"\[L(\d{1,6})(?:\s*[-–]\s*L?(\d{1,6}))?\]")
STEP_RE = re.compile(r"\[S(\d{1,7})\]")
CODE_RE = re.compile(r"`([^`\n]{1,300})`")
CODE_CHARS = set("()[]{};=<>+-*/%&|!^~?:.,")


def _squash(s: str) -> str:
    return "".join(s.split())


@dataclass
class Checker:
    code: str
    n_steps: int
    _n_lines: int = 0
    _squashed: str = ""
    cited_lines: set[int] = field(default_factory=set)
    dropped: int = 0

    def __post_init__(self) -> None:
        self._n_lines = len(self.code.split("\n"))
        self._squashed = _squash(self.code)

    def check(self, paragraph: str) -> bool:
        lines: set[int] = set()
        for m in LINE_RE.finditer(paragraph):
            a = int(m.group(1))
            b = int(m.group(2)) if m.group(2) else a
            if not (1 <= a <= b <= self._n_lines) or b - a > 200:
                return self._drop()
            lines.update(range(a, b + 1))
        for m in STEP_RE.finditer(paragraph):
            if not (1 <= int(m.group(1)) <= self.n_steps):
                return self._drop()
        for m in CODE_RE.finditer(paragraph):
            span = m.group(1)
            if len(span.strip()) >= 4 and CODE_CHARS & set(span) and _squash(span) not in self._squashed:
                return self._drop()
        self.cited_lines |= lines
        return True

    def _drop(self) -> bool:
        self.dropped += 1
        return False


class ParagraphSplitter:
    """Gom chữ stream thành từng đoạn (ngăn bởi dòng trống) để kiểm tra trước khi gửi đi."""

    def __init__(self) -> None:
        self._buf = ""

    def feed(self, text: str) -> list[str]:
        self._buf += text
        parts = re.split(r"\n\s*\n", self._buf)
        self._buf = parts.pop()
        return [p.strip() for p in parts if p.strip()]

    def flush(self) -> list[str]:
        rest, self._buf = self._buf.strip(), ""
        return [rest] if rest else []
