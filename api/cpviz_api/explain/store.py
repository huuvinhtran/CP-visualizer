"""Cache lời giải thích trong bảng ai_explanations (có từ bước 4)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ..models import ai_explanations
from ..util import sha256_hex
from .prompt import PROMPT_VERSION


def request_key(run_cache_key: str, language: str, model: str, step_from: int | None = None,
                step_to: int | None = None, scope: str = "whole") -> str:
    raw = "|".join(map(str, (run_cache_key, step_from, step_to, language, scope, PROMPT_VERSION, model)))
    return sha256_hex(raw.encode())


def view(row) -> dict:
    return {"id": row["id"], "explanation": row["explanation"], "cited_lines": list(row["cited_lines"] or []),
            "cited_lines_ok": bool(row["cited_lines_ok"]), "model": row["model"], "language": row["language"]}


async def get(db, key: str):
    async with db.connect() as conn:
        return (await conn.execute(select(ai_explanations).where(ai_explanations.c.request_key == key))).mappings().first()


async def put(db, **values):
    async with db.begin() as conn:
        stmt = insert(ai_explanations).values(**values).on_conflict_do_nothing(index_elements=["request_key"])
        await conn.execute(stmt)
        return (await conn.execute(select(ai_explanations).where(
            ai_explanations.c.request_key == values["request_key"]))).mappings().first()
