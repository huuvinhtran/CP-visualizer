"""Định dạng lỗi chung: {"error": {"code": "...", "message": "...", ...}}.

`code` là chuỗi máy đọc (frontend dịch theo file ngôn ngữ, F13); `message` là câu tiếng Việt
dự phòng. Không bao giờ đưa chi tiết nội bộ (stack trace, câu SQL) vào message.
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, *, headers: dict[str, str] | None = None,
                 **extra: Any) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.headers = headers or {}
        self.extra = extra


def _body(code: str, message: str, **extra: Any) -> dict:
    return {"error": {"code": code, "message": message, **extra}}


_STATUS_CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
                 405: "method_not_allowed", 409: "conflict", 410: "gone", 413: "too_large",
                 415: "unsupported_media_type", 429: "rate_limited", 503: "unavailable"}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_req: Request, exc: ApiError):
        return JSONResponse(_body(exc.code, exc.message, **exc.extra), status_code=exc.status,
                            headers=exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_req: Request, exc: StarletteHTTPException):
        code = _STATUS_CODES.get(exc.status_code, "error")
        msg = exc.detail if isinstance(exc.detail, str) else code
        if exc.status_code == 413:
            msg = "Yêu cầu quá lớn"
        return JSONResponse(_body(code, msg), status_code=exc.status_code,
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_req: Request, exc: RequestValidationError):
        details = [{"loc": [str(x) for x in e.get("loc", ())], "type": e.get("type")}
                   for e in exc.errors()[:10]]
        return JSONResponse(_body("invalid_request", "Dữ liệu gửi lên không hợp lệ", details=details),
                            status_code=422)
