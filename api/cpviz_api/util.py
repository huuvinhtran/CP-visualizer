"""Tiện ích nhỏ: sinh ID, băm, chuẩn hoá xuống dòng, khoá cache."""
from __future__ import annotations

import hashlib
import secrets
import string

BASE62 = string.digits + string.ascii_letters


def random_base62(n: int) -> str:
    return "".join(secrets.choice(BASE62) for _ in range(n))


def new_run_id() -> str:
    """22 ký tự base62 (~131 bit): ID lượt chạy là "khoá" để xem lượt đó, không đoán được."""
    return random_base62(22)


def new_share_slug() -> str:
    """10 ký tự base62 (~59,5 bit): xác suất trùng ~6e-7 khi đã có 1 triệu link."""
    return random_base62(10)


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def normalize_newlines(text: str) -> str:
    """Giống sandbox/cpviz_sandbox/job.py: CRLF và CR đơn lẻ → LF.

    Phải gọi trên code và input TRƯỚC khi lưu, tính khoá cache và kiểm tra lại trace: worker
    chuẩn hoá trước khi chạy nên trace["code"] là bản LF.
    """
    return text.replace("\r\n", "\n").replace("\r", "\n")


def cache_key(code: str, stdin: str, std: str, engine_version: str, toolchain_id: str,
              trace_format: int = 1) -> str:
    """SHA-256 trên mã hoá có tiền tố độ dài (không thể ghép hai trường thành một)."""
    h = hashlib.sha256()
    for part in ("cpviz-cache-v1", code, stdin, std, engine_version, toolchain_id, str(trace_format)):
        b = part.encode()
        h.update(len(b).to_bytes(8, "big"))
        h.update(b)
    return h.hexdigest()


def utf8_len(text: str) -> int | None:
    """Số byte UTF-8, hoặc None nếu chuỗi có nửa cặp surrogate (JSON cho phép "\\ud800")."""
    try:
        return len(text.encode("utf-8"))
    except UnicodeEncodeError:
        return None
