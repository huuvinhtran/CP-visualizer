"""Rate limit cửa sổ cố định trên Valkey (INCR + EXPIRE, không cần Lua).

Khoá: `cpviz:rl:<phạm vi>:<định danh>:<số thứ tự cửa sổ>`. Định danh là ID trình duyệt ngẫu
nhiên hoặc HMAC của IP, không bao giờ là IP thô. Cửa sổ cố định cho phép dồn tối đa gấp đôi
ở ranh giới hai cửa sổ; chấp nhận được cho mục đích chống lạm dụng.

Nếu Valkey không trả lời, rơi về bộ đếm trong bộ nhớ của tiến trình (vẫn chặn được một máy
spam một tiến trình API) và ghi cảnh báo, thay vì chặn hết mọi người hoặc mở toang.
"""
from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass

log = logging.getLogger("cpviz_api.ratelimit")


@dataclass
class Hit:
    allowed: bool
    count: int
    limit: int
    retry_after: int


class RateLimiter:
    def __init__(self, valkey, prefix: str = "cpviz:rl") -> None:
        self.valkey = valkey
        self.prefix = prefix
        self._mem: dict[str, tuple[int, float]] = {}
        self._warned = 0.0

    def _key(self, scope: str, ident: str, window: int, now: float) -> tuple[str, float]:
        bucket = int(now // window)
        return f"{self.prefix}:{scope}:{ident}:{bucket}", (bucket + 1) * window

    async def hit(self, scope: str, ident: str, limit: int, window: int, *, cost: int = 1,
                  now: float | None = None) -> Hit:
        now = time.time() if now is None else now
        key, reset_at = self._key(scope, ident, window, now)
        count = await self._incr(key, cost, window)
        retry = max(1, math.ceil(reset_at - now))
        return Hit(count <= limit, count, limit, retry)

    async def peek(self, scope: str, ident: str, window: int, *, now: float | None = None) -> int:
        now = time.time() if now is None else now
        key, _ = self._key(scope, ident, window, now)
        try:
            v = await self.valkey.get(key)
            return int(v or 0)
        except Exception as e:  # noqa: BLE001
            self._warn(e)
            c, exp = self._mem.get(key, (0, 0.0))
            return c if exp > now else 0

    async def _incr(self, key: str, cost: int, window: int) -> int:
        try:
            async with self.valkey.pipeline(transaction=False) as pipe:
                pipe.incrby(key, cost)
                pipe.expire(key, window + 60)
                count, _ = await pipe.execute()
            return int(count)
        except Exception as e:  # noqa: BLE001
            self._warn(e)
            return self._mem_incr(key, cost, window)

    def _mem_incr(self, key: str, cost: int, window: int) -> int:
        now = time.time()
        if len(self._mem) > 100_000:
            self._mem = {k: v for k, v in self._mem.items() if v[1] > now}
        c, exp = self._mem.get(key, (0, 0.0))
        if exp <= now:
            c, exp = 0, now + window + 60
        c += cost
        self._mem[key] = (c, exp)
        return c

    def _warn(self, e: Exception) -> None:
        if time.time() - self._warned > 60:
            self._warned = time.time()
            log.warning("Valkey lỗi (%s): rate limit tạm dùng bộ đếm trong bộ nhớ", type(e).__name__)
