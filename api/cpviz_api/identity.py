"""Định danh ẩn danh: cookie trình duyệt có ký HMAC và IP băm HMAC.

- Cookie `cpviz_bid` = "v1.<id ngẫu nhiên>.<chữ ký>": chỉ dùng để rate limit theo trình duyệt
  (EventSource không đặt được header, nên phải là cookie). HttpOnly, SameSite=Lax, Secure.
  Khi Turnstile bật, cookie chỉ được cấp sau khi qua thử thách (POST /api/v1/session), nên
  không thể tự sinh vô hạn ID để lách giới hạn 30 lượt/giờ.
- IP thật: CF-Connecting-IP (chỉ khi bật trust_cloudflare), X-Forwarded-For (chỉ khi kết nối đến
  từ proxy tin cậy, lấy địa chỉ không tin cậy gần nhất), còn lại là địa chỉ kết nối. IPv6 gộp
  theo /64 (một máy thường có cả dải /64).
- IP lưu và dùng làm khoá rate limit dưới dạng HMAC-SHA256 với khoá suy ra theo tháng từ
  CPVIZ_IP_HASH_SECRET: không dò ngược được từ không gian 4,3 tỷ IPv4 nếu không có khoá, và
  "muối" tự đổi mỗi tháng nên không nối được hai tháng với nhau. Không bao giờ gửi sang
  Anthropic hay bên thứ ba.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import secrets
import time

from fastapi import Request, Response

from .config import Settings

COOKIE_VERSION = "v1"


def _sign(secret: str, value: str) -> str:
    mac = hmac.new(secret.encode(), f"bid:{COOKIE_VERSION}:{value}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip("=")[:32]


def new_browser_cookie(settings: Settings) -> tuple[str, str]:
    """(id trình duyệt, giá trị cookie)."""
    bid = secrets.token_urlsafe(16)
    return bid, f"{COOKIE_VERSION}.{bid}.{_sign(settings.cookie_secret, bid)}"


def read_browser_id(settings: Settings, request: Request) -> str | None:
    raw = request.cookies.get(settings.cookie_name)
    if not raw or len(raw) > 200:
        return None
    parts = raw.split(".")
    if len(parts) != 3 or parts[0] != COOKIE_VERSION or not parts[1]:
        return None
    if not hmac.compare_digest(parts[2], _sign(settings.cookie_secret, parts[1])):
        return None
    return parts[1]


def set_browser_cookie(settings: Settings, response: Response, value: str) -> None:
    response.set_cookie(settings.cookie_name, value, max_age=settings.cookie_max_age_s,
                        httponly=True, secure=settings.cookie_secure, samesite="lax", path="/api")


def _parse_ip(value: str | None):
    if not value:
        return None
    value = value.strip()
    if value.startswith("[") and "]" in value:  # [v6]:port
        value = value[1:value.index("]")]
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def client_ip(settings: Settings, request: Request) -> str:
    peer = _parse_ip(request.client.host if request.client else None)
    trusted_peer = peer is not None and any(peer in n for n in settings.trusted_networks)
    if trusted_peer and settings.trust_cloudflare:
        cf = _parse_ip(request.headers.get("cf-connecting-ip"))
        if cf is not None:
            return str(cf)
    if trusted_peer:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            # đi từ phải sang trái, bỏ qua các proxy tin cậy
            for hop in reversed([h for h in xff.split(",") if h.strip()][-10:]):
                ip = _parse_ip(hop)
                if ip is None:
                    break
                if not any(ip in n for n in settings.trusted_networks):
                    return str(ip)
    return str(peer) if peer is not None else "0.0.0.0"


def ip_bucket(ip: str) -> str:
    """IPv4 nguyên địa chỉ; IPv6 gộp theo /64 (IPv4-mapped về IPv4)."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return "invalid"
    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped is not None:
            return str(addr.ipv4_mapped)
        return str(ipaddress.ip_network(f"{addr}/64", strict=False))
    return str(addr)


def ip_hmac(settings: Settings, ip: str, now: float | None = None) -> str:
    month = time.strftime("%Y-%m", time.gmtime(now if now is not None else time.time()))
    key = hmac.new(settings.ip_hash_secret.encode(), f"ip-key:{month}".encode(), hashlib.sha256).digest()
    return hmac.new(key, ip_bucket(ip).encode(), hashlib.sha256).hexdigest()[:32]
