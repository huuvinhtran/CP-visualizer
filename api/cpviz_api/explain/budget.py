"""Trần chi phí AI trên Valkey: số lượt gọi model mỗi ngày mỗi trình duyệt, tổng micro-USD mỗi
ngày toàn hệ thống, và cờ tạm dừng tới hết ngày khi Anthropic báo hết hạn mức. Ngày tính theo UTC.
Lượt trúng cache không bị tính."""
from __future__ import annotations

import logging
import time

from ..errors import ApiError

log = logging.getLogger("cpviz_api.explain")
DAY = 86400


def _paused_key(now: float) -> str:
    return f"cpviz:ai:paused:{int(now // DAY)}"


def _seconds_to_midnight(now: float) -> int:
    return max(1, int(DAY - now % DAY))


class Budget:
    def __init__(self, ctx) -> None:
        self.ctx = ctx
        self.s = ctx.settings

    async def is_paused(self, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        try:
            if await self.ctx.valkey.get(_paused_key(now)):
                return True
        except Exception as e:  # noqa: BLE001
            log.warning("không đọc được cờ tạm dừng AI: %s", type(e).__name__)
        spent = await self.ctx.limiter.peek("ai_usd", "all", DAY, now=now)
        return spent >= int(self.s.ai_daily_usd * 1_000_000)

    async def admit(self, browser_id: str) -> None:
        now = time.time()
        if await self.is_paused(now):
            raise ApiError(503, "ai_paused", "Giải thích AI tạm dừng tới hết ngày",
                           headers={"Retry-After": str(_seconds_to_midnight(now))})
        hit = await self.ctx.limiter.hit("ai_browser", browser_id, self.s.ai_per_browser_daily, DAY, now=now)
        if not hit.allowed:
            raise ApiError(429, "ai_quota", f"Bạn đã dùng hết {self.s.ai_per_browser_daily} lượt giải thích hôm nay",
                           headers={"Retry-After": str(hit.retry_after)}, retry_after=hit.retry_after)

    async def charge(self, micro_usd: int) -> None:
        if micro_usd > 0:
            await self.ctx.limiter.hit("ai_usd", "all", 1 << 62, DAY, cost=micro_usd)

    async def pause_today(self) -> None:
        now = time.time()
        try:
            await self.ctx.valkey.set(_paused_key(now), "1", ex=_seconds_to_midnight(now) + 60)
        except Exception as e:  # noqa: BLE001
            log.warning("không đặt được cờ tạm dừng AI: %s", type(e).__name__)
