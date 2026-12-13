"""Ứng dụng FastAPI.

    uvicorn cpviz_api.main:app --proxy-headers --forwarded-allow-ips=<IP của Caddy>

Lifespan: mở kết nối Postgres + Valkey, nạp engine (dấu vân tay, bộ kiểm tra trace), bật bộ
nghe pub/sub và việc nền (reaper, dọn dữ liệu). Migration không chạy tự động: dùng
`python -m cpviz_api migrate` trước khi khởi động bản mới.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import errors, maintenance
from .config import Settings
from .context import AppContext
from .explain import router as explain_router
from .routes_internal import router as internal_router
from .routes_public import router as public_router

log = logging.getLogger("cpviz_api")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        ctx = AppContext.create(settings)
        app.state.ctx = ctx
        ctx.hub.start()
        bg = asyncio.create_task(maintenance.run_forever(ctx), name="cpviz-maintenance") \
            if settings.background else None
        log.info("API sẵn sàng: engine %s, toolchain %s", ctx.engine.fingerprint, settings.toolchain_id)
        try:
            yield
        finally:
            if bg is not None:
                bg.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await bg
            await ctx.hub.stop()
            await ctx.aclose()

    app = FastAPI(title="CP Visualizer API", version="0.1.0", lifespan=lifespan,
                  max_body_size=settings.max_public_body,
                  docs_url="/api/docs" if settings.env != "production" else None,
                  redoc_url=None, openapi_url="/api/openapi.json" if settings.env != "production" else None)
    errors.install(app)
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                           allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "X-Delete-Token"])
    app.include_router(public_router)
    app.include_router(internal_router)
    app.include_router(explain_router)
    return app


def __getattr__(name: str):
    # `uvicorn cpviz_api.main:app`: chỉ dựng app khi thật sự được hỏi tới
    if name == "app":
        return create_app()
    raise AttributeError(name)
