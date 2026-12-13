"""Cấu hình API, đọc từ biến môi trường CPVIZ_*.

Mọi con số mặc định lấy từ phạm vi MVP (docs/mvp-scope.md) và nghiên cứu bước 4. Bí mật
(khoá ký cookie, khoá băm IP) bắt buộc ở production (`CPVIZ_ENV=production`); ở môi trường
dev nếu thiếu sẽ sinh ngẫu nhiên mỗi lần khởi động (cookie cũ mất hiệu lực).
"""
from __future__ import annotations

import dataclasses
import ipaddress
import logging
import os
import secrets
from dataclasses import dataclass, field

log = logging.getLogger("cpviz_api")

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_ENGINE_DIR = os.path.join(_REPO, "engine", "cpviz_engine")

KIB = 1024
MIB = 1024 * 1024


def _env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def _bool(name: str, default: bool) -> bool:
    v = _env(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    v = _env(name)
    return int(v) if v is not None else default


def _float(name: str, default: float) -> float:
    v = _env(name)
    return float(v) if v is not None else default


def _list(name: str, default: list[str]) -> list[str]:
    v = _env(name)
    if v is None:
        return list(default)
    return [x.strip() for x in v.split(",") if x.strip()]


@dataclass
class Settings:
    env: str = "development"                      # development | test | production
    database_url: str = "postgresql+asyncpg://postgres@127.0.0.1:5432/cpviz"
    valkey_url: str = "redis://127.0.0.1:6379/0"   # Valkey nói giao thức Redis

    # bí mật (không bao giờ đặt trên máy worker)
    cookie_secret: str = ""
    ip_hash_secret: str = ""

    # định danh trình duyệt + Turnstile (để trống secret = tắt Turnstile)
    cookie_name: str = "cpviz_bid"
    cookie_secure: bool = True
    cookie_max_age_s: int = 365 * 24 * 3600
    turnstile_secret: str = ""
    turnstile_site_key: str = ""
    turnstile_verify_url: str = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

    # IP thật: CF-Connecting-IP chỉ khi bật trust_cloudflare; X-Forwarded-For chỉ từ proxy tin cậy
    trust_cloudflare: bool = False
    trusted_proxies: list[str] = field(default_factory=lambda: ["127.0.0.1/32", "::1/128"])
    cors_origins: list[str] = field(default_factory=list)

    # giới hạn input (khớp sandbox: job.MAX_CODE_BYTES / MAX_STDIN_BYTES)
    max_code_bytes: int = 64 * KIB
    max_stdin_bytes: int = 64 * KIB
    max_public_body: int = 256 * KIB
    max_result_body: int = 16 * MIB               # body (đã nén) worker gửi về
    max_result_json: int = 17 * MIB               # sau giải nén: trace ≤ 16 MiB + phong bì
    max_steps: int = 3000
    std_options: tuple[str, ...] = ("gnu++17", "gnu++20")
    default_std: str = "gnu++17"

    # rate limit (cửa sổ cố định trên Valkey)
    runs_per_hour_browser: int = 30
    runs_per_hour_ip_soft: int = 120              # quá ngưỡng: đòi Turnstile mỗi lượt (nếu bật)
    runs_per_hour_ip_hard: int = 600              # quá ngưỡng: 429 luôn
    shares_per_day_browser: int = 30
    feedback_per_hour_browser: int = 60
    sessions_per_hour_ip: int = 60
    max_queue: int = 50                           # quá: 503 + Retry-After
    read_only: bool = False                       # ép chế độ chỉ xem (ngoài công tắc trong DB)

    # hàng đợi
    lease_seconds: int = 60
    lease_wait_max_s: float = 25.0
    max_attempts: int = 3
    worker_slots_hint: int = 3
    avg_job_seconds: float = 3.0

    # lưu trữ
    unshared_run_ttl_days: int = 7
    ip_hash_ttl_days: int = 30
    share_ttl_days: int = 400                     # ≥ 12 tháng kể từ lần mở cuối
    tombstone_ttl_days: int = 400                 # link đã xoá trả 410 trong chừng này ngày

    # engine
    engine_dir: str = DEFAULT_ENGINE_DIR
    toolchain_id: str = "ubuntu24.04-gcc13"       # tăng khi đổi ảnh worker (nằm trong khoá cache)
    detect_timeout_s: float = 5.0
    detect_concurrency: int = 2
    detect_memory_mb: int = 512

    # SSE
    sse_max_seconds: float = 120.0
    sse_max_connections: int = 500
    sse_poll_s: float = 2.0

    # giải thích AI (bước 6): không có khoá và không bật ai_fake thì tắt
    anthropic_api_key: str = field(default="", repr=False)
    ai_model: str = "claude-haiku-5-5"
    ai_effort: str = "medium"
    ai_fake: bool = False
    ai_daily_usd: float = 2.0
    ai_per_browser_daily: int = 10
    ai_max_input_tokens: int = 30_000
    ai_max_output_tokens: int = 1_000
    ai_timeout_s: float = 30.0

    # việc nền
    background: bool = True
    reaper_interval_s: float = 5.0
    cleanup_interval_s: float = 3600.0

    def __post_init__(self) -> None:
        self.trusted_networks = [ipaddress.ip_network(n, strict=False) for n in self.trusted_proxies]

    @property
    def turnstile_enabled(self) -> bool:
        return bool(self.turnstile_secret)

    @classmethod
    def from_env(cls, **overrides) -> "Settings":
        d = cls()
        kw = dict(
            env=_env("CPVIZ_ENV", d.env),
            database_url=_env("CPVIZ_DATABASE_URL", d.database_url),
            valkey_url=_env("CPVIZ_VALKEY_URL", d.valkey_url),
            cookie_secret=_env("CPVIZ_COOKIE_SECRET", ""),
            ip_hash_secret=_env("CPVIZ_IP_HASH_SECRET", ""),
            cookie_secure=_bool("CPVIZ_COOKIE_SECURE", d.cookie_secure),
            turnstile_secret=_env("CPVIZ_TURNSTILE_SECRET", ""),
            turnstile_site_key=_env("CPVIZ_TURNSTILE_SITE_KEY", ""),
            trust_cloudflare=_bool("CPVIZ_TRUST_CLOUDFLARE", d.trust_cloudflare),
            trusted_proxies=_list("CPVIZ_TRUSTED_PROXIES", d.trusted_proxies),
            cors_origins=_list("CPVIZ_CORS_ORIGINS", d.cors_origins),
            runs_per_hour_browser=_int("CPVIZ_RUNS_PER_HOUR_BROWSER", d.runs_per_hour_browser),
            runs_per_hour_ip_soft=_int("CPVIZ_RUNS_PER_HOUR_IP", d.runs_per_hour_ip_soft),
            runs_per_hour_ip_hard=_int("CPVIZ_RUNS_PER_HOUR_IP_HARD", d.runs_per_hour_ip_hard),
            shares_per_day_browser=_int("CPVIZ_SHARES_PER_DAY_BROWSER", d.shares_per_day_browser),
            max_queue=_int("CPVIZ_MAX_QUEUE", d.max_queue),
            read_only=_bool("CPVIZ_READ_ONLY", d.read_only),
            lease_seconds=_int("CPVIZ_LEASE_SECONDS", d.lease_seconds),
            max_attempts=_int("CPVIZ_MAX_ATTEMPTS", d.max_attempts),
            engine_dir=_env("CPVIZ_ENGINE_DIR", d.engine_dir),
            toolchain_id=_env("CPVIZ_TOOLCHAIN_ID", d.toolchain_id),
            detect_timeout_s=_float("CPVIZ_DETECT_TIMEOUT_S", d.detect_timeout_s),
            background=_bool("CPVIZ_BACKGROUND", d.background),
            anthropic_api_key=_env("CPVIZ_ANTHROPIC_API_KEY", "") or "",
            ai_model=_env("CPVIZ_AI_MODEL", d.ai_model),
            ai_effort=_env("CPVIZ_AI_EFFORT", d.ai_effort),
            ai_fake=_bool("CPVIZ_AI_FAKE", d.ai_fake),
            ai_daily_usd=_float("CPVIZ_AI_DAILY_USD", d.ai_daily_usd),
            ai_per_browser_daily=_int("CPVIZ_AI_PER_BROWSER_DAILY", d.ai_per_browser_daily),
        )
        kw.update(overrides)
        s = cls(**kw)
        s.check_secrets()
        return s

    def replace(self, **changes) -> "Settings":
        return dataclasses.replace(self, **changes)

    def check_secrets(self) -> None:
        for name in ("cookie_secret", "ip_hash_secret"):
            val = getattr(self, name)
            if val and len(val) >= 32:
                continue
            if self.env == "production":
                raise RuntimeError(f"CPVIZ_{name.upper()} phải có ít nhất 32 ký tự ở production")
            if val:
                log.warning("%s ngắn hơn 32 ký tự: chỉ chấp nhận ngoài production", name)
                continue
            setattr(self, name, secrets.token_urlsafe(32))
            log.warning("CPVIZ_%s chưa đặt: dùng khoá ngẫu nhiên tạm thời (dev)", name.upper())
