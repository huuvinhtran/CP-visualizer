"""Kiểm tra token Cloudflare Turnstile phía server (tuỳ chọn: tắt khi không có secret).

Token dài tối đa 2048 ký tự, sống 300 giây, chỉ dùng được một lần. Không gửi IP người dùng
sang Cloudflare (tham số `remoteip` là tuỳ chọn) để tối giản dữ liệu chuyển đi.
"""
from __future__ import annotations

import logging

import httpx

log = logging.getLogger("cpviz_api.turnstile")

MAX_TOKEN_LEN = 2048


class Turnstile:
    def __init__(self, secret: str, verify_url: str, client: httpx.AsyncClient | None = None) -> None:
        self.secret = secret
        self.verify_url = verify_url
        self.client = client or httpx.AsyncClient(timeout=5.0)

    @property
    def enabled(self) -> bool:
        return bool(self.secret)

    async def verify(self, token: str | None) -> bool:
        if not self.enabled:
            return True
        if not token or len(token) > MAX_TOKEN_LEN:
            return False
        try:
            r = await self.client.post(self.verify_url, data={"secret": self.secret, "response": token})
            data = r.json()
        except (httpx.HTTPError, ValueError) as e:
            log.warning("không gọi được Turnstile: %s", type(e).__name__)
            return False
        return bool(isinstance(data, dict) and data.get("success") is True)

    async def aclose(self) -> None:
        await self.client.aclose()
