"""Lệnh quản trị API.

    python -m cpviz_api migrate                       # alembic upgrade head
    python -m cpviz_api worker-token create <tên>     # in token MỘT lần, đặt lên máy worker
    python -m cpviz_api worker-token list
    python -m cpviz_api worker-token revoke <tên>
    python -m cpviz_api read-only on|off|status       # công tắc "chỉ xem" toàn hệ thống
    python -m cpviz_api cleanup                       # reaper + dọn dữ liệu hết hạn một lần
    python -m cpviz_api engine-version                # dấu vân tay engine API đang dùng

Đọc cấu hình từ biến môi trường CPVIZ_* như API.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import os
import secrets
import sys

from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import create_async_engine

from .config import Settings
from .models import app_flags, worker_tokens
from .routes_internal import TOKEN_PREFIX
from .util import sha256_hex

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def migrate(settings: Settings, revision: str = "head") -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(os.path.join(HERE, "alembic.ini"))
    cfg.attributes["database_url"] = settings.database_url
    command.upgrade(cfg, revision)


async def _token_create(settings: Settings, name: str) -> str:
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    db = create_async_engine(settings.database_url)
    try:
        async with db.begin() as conn:
            await conn.execute(insert(worker_tokens).values(name=name, token_hash=sha256_hex(token)))
    finally:
        await db.dispose()
    return token


async def _token_list(settings: Settings) -> list[dict]:
    db = create_async_engine(settings.database_url)
    try:
        async with db.connect() as conn:
            rows = (await conn.execute(select(worker_tokens).order_by(worker_tokens.c.id))).mappings().all()
    finally:
        await db.dispose()
    return [dict(r) for r in rows]


async def _token_revoke(settings: Settings, name: str) -> bool:
    db = create_async_engine(settings.database_url)
    try:
        async with db.begin() as conn:
            res = await conn.execute(update(worker_tokens).where(worker_tokens.c.name == name,
                                                                 worker_tokens.c.revoked_at.is_(None))
                                     .values(revoked_at=dt.datetime.now(dt.timezone.utc)).returning(worker_tokens.c.id))
            return res.first() is not None
    finally:
        await db.dispose()


async def _read_only(settings: Settings, value: str | None) -> str:
    db = create_async_engine(settings.database_url)
    try:
        async with db.begin() as conn:
            if value is not None:
                stmt = pg_insert(app_flags).values(name="read_only", value=value)
                await conn.execute(stmt.on_conflict_do_update(
                    index_elements=[app_flags.c.name],
                    set_=dict(value=value, updated_at=dt.datetime.now(dt.timezone.utc))))
            v = (await conn.execute(select(app_flags.c.value).where(app_flags.c.name == "read_only"))).scalar()
    finally:
        await db.dispose()
    return v or "off"


async def _cleanup(settings: Settings) -> dict:
    from . import maintenance
    from .context import AppContext

    ctx = AppContext.create(settings)
    try:
        requeued, finished = await maintenance.reap_once(ctx)
        counts = await maintenance.cleanup_once(ctx)
    finally:
        await ctx.aclose()
    return {"requeued": len(requeued), "lease_expired": len(finished), "cleanup": counts}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cpviz_api", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("migrate")
    m.add_argument("revision", nargs="?", default="head")
    wt = sub.add_parser("worker-token")
    wt.add_argument("action", choices=["create", "list", "revoke"])
    wt.add_argument("name", nargs="?")
    ro = sub.add_parser("read-only")
    ro.add_argument("value", choices=["on", "off", "status"])
    sub.add_parser("cleanup")
    sub.add_parser("engine-version")
    args = ap.parse_args(argv)
    if args.cmd == "engine-version":   # không cần DB hay bí mật (CI so ảnh API với ảnh worker)
        from .config import DEFAULT_ENGINE_DIR
        from .engine_bridge import Engine
        print(Engine(os.environ.get("CPVIZ_ENGINE_DIR") or DEFAULT_ENGINE_DIR).fingerprint)
        return 0
    settings = Settings.from_env(background=False)

    if args.cmd == "migrate":
        migrate(settings, args.revision)
    elif args.cmd == "worker-token":
        if args.action in ("create", "revoke") and not args.name:
            ap.error("cần tên worker")
        if args.action == "create":
            token = asyncio.run(_token_create(settings, args.name))
            print(token)
            print(f"# Token của worker '{args.name}' chỉ hiện một lần. Đặt vào CPVIZ_WORKER_TOKEN "
                  "trên máy worker (không đặt khoá DB/AI ở đó).", file=sys.stderr)
        elif args.action == "list":
            for r in asyncio.run(_token_list(settings)):
                state = "thu hồi" if r["revoked_at"] else "hoạt động"
                print(f"{r['name']:20s} {state:10s} lần cuối: {r['last_seen_at']}  engine: {r['last_engine_version']}"
                      f"  xong: {r['jobs_done']}  bị từ chối: {r['invalid_results']}")
        else:
            ok = asyncio.run(_token_revoke(settings, args.name))
            print("đã thu hồi" if ok else "không có token đang hoạt động với tên này")
            return 0 if ok else 1
    elif args.cmd == "read-only":
        v = asyncio.run(_read_only(settings, None if args.value == "status" else args.value))
        print(f"chế độ chỉ xem: {v}" + (" (CPVIZ_READ_ONLY ép bật)" if settings.read_only else ""))
    elif args.cmd == "cleanup":
        print(asyncio.run(_cleanup(settings)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
