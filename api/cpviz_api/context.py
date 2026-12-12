"""Trạng thái dùng chung của một tiến trình API (kết nối DB, Valkey, engine...)."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

import valkey.asyncio as valkey_asyncio
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from .config import Settings
from .engine_bridge import Engine
from .events import EventHub
from .models import app_flags
from .ratelimit import RateLimiter
from .turnstile import Turnstile

READ_ONLY_FLAG = "read_only"


@dataclass
class AppContext:
    settings: Settings
    db: AsyncEngine
    valkey: object
    limiter: RateLimiter
    hub: EventHub
    engine: Engine
    turnstile: Turnstile
    sse_connections: int = 0
    _flag_cache: dict = field(default_factory=dict)
    explainer: object = None
    background_tasks: set = field(default_factory=set)

    @classmethod
    def create(cls, settings: Settings) -> "AppContext":
        db = create_async_engine(settings.database_url, pool_size=10, max_overflow=10,
                                 pool_pre_ping=True)
        vk = valkey_asyncio.from_url(settings.valkey_url, socket_timeout=2.0,
                                     socket_connect_timeout=2.0, health_check_interval=30)
        # client nghe pub/sub: socket_timeout=None (thư viện mặc định 5 s, sẽ cắt kết nối khi
        # kênh im lặng); health_check_interval gửi PING để phát hiện kết nối chết.
        listener = valkey_asyncio.from_url(settings.valkey_url, socket_timeout=None,
                                           socket_connect_timeout=2.0, socket_keepalive=True,
                                           health_check_interval=30)
        return cls(
            settings=settings, db=db, valkey=vk, limiter=RateLimiter(vk), hub=EventHub(vk, listener),
            engine=Engine(settings.engine_dir, detect_timeout_s=settings.detect_timeout_s,
                          detect_concurrency=settings.detect_concurrency,
                          detect_memory_mb=settings.detect_memory_mb),
            turnstile=Turnstile(settings.turnstile_secret, settings.turnstile_verify_url),
            explainer=_make_explainer(settings),
        )

    async def aclose(self) -> None:
        if self.background_tasks:
            await asyncio.gather(*self.background_tasks, return_exceptions=True)
        if hasattr(self.explainer, "aclose"):
            await self.explainer.aclose()
        await self.turnstile.aclose()
        await self.valkey.aclose()
        await self.db.dispose()

    async def read_only(self) -> bool:
        """Chế độ chỉ xem: ép bằng CPVIZ_READ_ONLY, hoặc bật/tắt không cần khởi động lại
        bằng `python -m cpviz_api read-only on|off` (lưu trong bảng app_flags, cache 5 giây)."""
        if self.settings.read_only:
            return True
        cached = self._flag_cache.get(READ_ONLY_FLAG)
        now = time.monotonic()
        if cached and now - cached[1] < 5.0:
            return cached[0]
        async with self.db.connect() as conn:
            v = (await conn.execute(select(app_flags.c.value).where(app_flags.c.name == READ_ONLY_FLAG))).scalar()
        val = v == "on"
        self._flag_cache[READ_ONLY_FLAG] = (val, now)
        return val

    def invalidate_flags(self) -> None:
        self._flag_cache.clear()


def _make_explainer(settings: Settings):
    from .explain.explainer import ClaudeExplainer, FakeExplainer
    if settings.anthropic_api_key:
        return ClaudeExplainer(settings.anthropic_api_key, settings.ai_model, settings.ai_effort, settings.ai_timeout_s)
    if settings.ai_fake:
        return FakeExplainer(delay_s=0.0 if settings.env == "test" else 0.05)
    return None


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx
