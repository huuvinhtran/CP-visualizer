"""Bảng Postgres (SQLAlchemy Core). Migration tương ứng: alembic/versions/0001_initial.py.

- runs            mỗi lần bấm Chạy là một dòng; cũng là hàng đợi (state + lease_*)
- traces          trace đã kiểm tra, gzip, khoá là SHA-256 của JSON (nhiều run dùng chung)
- shares          link chia sẻ: slug base62 10 ký tự, chỉ lưu SHA-256 của mã xoá
- feedback        "nhãn này sai", 👍/👎 lời giải thích AI, báo cáo
- ai_explanations cache lời giải thích AI (bước 6 dùng)
- worker_tokens   token của máy worker (chỉ lưu SHA-256, thu hồi được)
- app_flags       công tắc toàn hệ thống (vd. chế độ chỉ xem)
"""
from __future__ import annotations

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, Identity,
                        Index, Integer, LargeBinary, MetaData, Table, Text, func, text)
from sqlalchemy.dialects.postgresql import JSONB

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
metadata = MetaData(naming_convention=NAMING)


def _ts(name: str, nullable: bool = True, default_now: bool = False) -> Column:
    return Column(name, DateTime(timezone=True), nullable=nullable,
                  server_default=func.now() if default_now else None)


RUN_STATES = ("queued", "running", "done")

worker_tokens = Table(
    "worker_tokens", metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("name", Text, nullable=False, unique=True),
    Column("token_hash", Text, nullable=False, unique=True),
    _ts("created_at", nullable=False, default_now=True),
    _ts("revoked_at"),
    _ts("last_seen_at"),
    Column("last_engine_version", Text),
    Column("last_toolchain", Text),
    Column("jobs_done", Integer, nullable=False, server_default="0"),
    Column("invalid_results", Integer, nullable=False, server_default="0"),
)

traces = Table(
    "traces", metadata,
    Column("sha256", Text, primary_key=True),
    Column("gz", LargeBinary, nullable=False),
    Column("raw_size", Integer, nullable=False),
    Column("gz_size", Integer, nullable=False),
    _ts("created_at", nullable=False, default_now=True),
)

runs = Table(
    "runs", metadata,
    Column("id", Text, primary_key=True),
    _ts("created_at", nullable=False, default_now=True),
    Column("code", Text, nullable=False),
    Column("stdin", Text, nullable=False),
    Column("std", Text, nullable=False),
    Column("code_sha256", Text, nullable=False),
    Column("cache_key", Text, nullable=False),
    Column("engine_version", Text, nullable=False),
    # hàng đợi
    Column("state", Text, nullable=False, server_default="queued"),
    Column("leader_id", Text, ForeignKey("runs.id", ondelete="SET NULL")),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("lease_token_hash", Text),
    _ts("leased_until"),
    Column("leased_by", Integer, ForeignKey("worker_tokens.id", ondelete="SET NULL")),
    _ts("started_at"),
    _ts("finished_at"),
    # kết quả
    Column("cached", Boolean, nullable=False, server_default="false"),
    Column("result_status", Text),
    Column("trace_status", Text),
    Column("trace_sha256", Text, ForeignKey("traces.sha256", ondelete="RESTRICT")),
    Column("result_meta", JSONB),
    Column("cacheable", Boolean, nullable=False, server_default="false"),
    Column("toolchain", Text),
    # nhận diện kỹ thuật (phân tích tĩnh, làm ở API)
    Column("detection", JSONB),
    Column("detection_status", Text),
    # lưu trữ / quyền riêng tư
    _ts("expires_at"),                # NULL = được giữ (đã chia sẻ)
    Column("ip_hmac", Text),          # HMAC của IP (khoá xoay theo tháng), xoá sau 30 ngày
    CheckConstraint("state IN ('queued', 'running', 'done')", name="state"),
)
Index("ix_runs_queue", runs.c.created_at, runs.c.id,
      postgresql_where=text("state = 'queued' AND leader_id IS NULL"))
Index("ix_runs_running_lease", runs.c.leased_until, postgresql_where=text("state = 'running'"))
Index("ix_runs_cache_hit", runs.c.cache_key, runs.c.finished_at,
      postgresql_where=text("state = 'done' AND cacheable"))
Index("ix_runs_inflight", runs.c.cache_key,
      postgresql_where=text("state IN ('queued', 'running') AND leader_id IS NULL"))
Index("ix_runs_leader", runs.c.leader_id, postgresql_where=text("leader_id IS NOT NULL"))
Index("ix_runs_expires", runs.c.expires_at, postgresql_where=text("expires_at IS NOT NULL"))
Index("ix_runs_trace", runs.c.trace_sha256)
Index("ix_runs_code_sha", runs.c.code_sha256)

shares = Table(
    "shares", metadata,
    Column("slug", Text, primary_key=True),
    Column("run_id", Text, ForeignKey("runs.id", ondelete="SET NULL")),
    Column("delete_token_hash", Text, nullable=False),
    _ts("created_at", nullable=False, default_now=True),
    _ts("last_opened_at", nullable=False, default_now=True),
    _ts("deleted_at"),
)
Index("ix_shares_run", shares.c.run_id)

FEEDBACK_KINDS = ("label_wrong", "ai_up", "ai_down", "ai_report", "general")

ai_explanations = Table(
    "ai_explanations", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("request_key", Text, nullable=False, unique=True),
    Column("run_cache_key", Text, nullable=False),
    Column("step_from", Integer),
    Column("step_to", Integer),
    Column("language", Text, nullable=False),
    Column("prompt_version", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("explanation", Text, nullable=False),
    Column("cited_lines", JSONB, nullable=False),
    Column("cited_lines_ok", Boolean, nullable=False),
    Column("input_tokens", Integer),
    Column("output_tokens", Integer),
    Column("cost_micro_usd", BigInteger),
    Column("latency_ms", Integer),
    _ts("created_at", nullable=False, default_now=True),
)

feedback = Table(
    "feedback", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    _ts("created_at", nullable=False, default_now=True),
    Column("run_id", Text, ForeignKey("runs.id", ondelete="SET NULL")),
    Column("share_slug", Text),
    Column("kind", Text, nullable=False),
    Column("technique_id", Text),
    Column("step", Integer),
    Column("explanation_id", BigInteger, ForeignKey("ai_explanations.id", ondelete="SET NULL")),
    Column("comment", Text),
    Column("code_snapshot", Text),      # chỉ với "nhãn sai": giữ lâu dài làm dữ liệu cho model v2
    CheckConstraint("kind IN ('label_wrong', 'ai_up', 'ai_down', 'ai_report', 'general')", name="kind"),
)

app_flags = Table(
    "app_flags", metadata,
    Column("name", Text, primary_key=True),
    Column("value", Text, nullable=False),
    _ts("updated_at", nullable=False, default_now=True),
)
