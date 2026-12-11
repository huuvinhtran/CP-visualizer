"""Kiểm tra đơn vị không cần Postgres/Valkey: định danh, khoá cache, parse kết quả, rate limit dự phòng."""
from __future__ import annotations

import gzip
import json

import pytest
from starlette.requests import Request

from cpviz_api.config import Settings
from cpviz_api.errors import ApiError
from cpviz_api.identity import client_ip, ip_bucket, ip_hmac, new_browser_cookie, read_browser_id
from cpviz_api.ratelimit import RateLimiter
from cpviz_api.results import ResultRejected, decompress_capped, parse_envelope, strict_json_loads
from cpviz_api.util import cache_key, normalize_newlines, utf8_len


def settings(**kw) -> Settings:
    return Settings(**{"cookie_secret": "c" * 40, "ip_hash_secret": "i" * 40, **kw})


def request(peer: str, headers: dict | None = None, cookie: str | None = None) -> Request:
    hdrs = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    if cookie:
        hdrs.append((b"cookie", cookie.encode()))
    return Request({"type": "http", "method": "GET", "path": "/", "headers": hdrs, "client": (peer, 1234),
                    "query_string": b""})


def test_browser_cookie_roundtrip_and_tamper():
    s = settings()
    bid, value = new_browser_cookie(s)
    assert read_browser_id(s, request("1.2.3.4", cookie=f"cpviz_bid={value}")) == bid
    forged = value.replace(bid, "attacker-chosen-id")
    assert read_browser_id(s, request("1.2.3.4", cookie=f"cpviz_bid={forged}")) is None
    assert read_browser_id(settings(cookie_secret="z" * 40), request("1.2.3.4", cookie=f"cpviz_bid={value}")) is None
    assert read_browser_id(s, request("1.2.3.4", cookie="cpviz_bid=garbage")) is None


def test_client_ip_trust_rules():
    s = settings(trusted_proxies=["10.0.0.0/8"])
    xff = {"X-Forwarded-For": "6.6.6.6, 198.51.100.1, 10.0.0.5"}
    # kết nối trực tiếp (không qua proxy tin cậy): bỏ qua header giả
    assert client_ip(s, request("198.51.100.9", xff)) == "198.51.100.9"
    # qua proxy tin cậy: lấy địa chỉ không tin cậy gần nhất từ bên phải
    assert client_ip(s, request("10.0.0.1", xff)) == "198.51.100.1"
    cf = {"CF-Connecting-IP": "203.0.113.5", **xff}
    assert client_ip(s, request("10.0.0.1", cf)) == "198.51.100.1"            # chưa bật trust_cloudflare
    s_cf = settings(trusted_proxies=["10.0.0.0/8"], trust_cloudflare=True)
    assert client_ip(s_cf, request("10.0.0.1", cf)) == "203.0.113.5"
    assert client_ip(s_cf, request("198.51.100.9", cf)) == "198.51.100.9"     # CF giả từ ngoài


def test_ip_bucket_and_monthly_hmac():
    assert ip_bucket("2001:db8:1:2:3:4:5:6") == ip_bucket("2001:db8:1:2:ffff::1") == "2001:db8:1:2::/64"
    assert ip_bucket("::ffff:192.0.2.1") == "192.0.2.1"
    s = settings()
    jan, feb = 1767225600, 1769904000   # 2026-01-01, 2026-02-01 UTC
    assert ip_hmac(s, "192.0.2.1", jan) == ip_hmac(s, "192.0.2.1", jan + 86400)
    assert ip_hmac(s, "192.0.2.1", jan) != ip_hmac(s, "192.0.2.1", feb)      # muối đổi theo tháng
    assert ip_hmac(s, "192.0.2.1", jan) != ip_hmac(s, "192.0.2.2", jan)
    assert "192.0.2.1" not in ip_hmac(s, "192.0.2.1", jan)


def test_cache_key_is_length_prefixed_and_sensitive():
    k = cache_key("ab", "c", "gnu++17", "e1", "t1")
    assert k != cache_key("a", "bc", "gnu++17", "e1", "t1")
    assert k != cache_key("ab", "c", "gnu++20", "e1", "t1")
    assert k != cache_key("ab", "c", "gnu++17", "e2", "t1")
    assert k != cache_key("ab", "c", "gnu++17", "e1", "t2")
    assert normalize_newlines("a\r\nb\rc\n") == "a\nb\nc\n"
    assert utf8_len("ữ") == 3 and utf8_len("\ud800") is None


def test_decompress_capped():
    data = b"x" * 5000
    assert decompress_capped(gzip.compress(data), 5000) == data
    with pytest.raises(ApiError) as e:
        decompress_capped(gzip.compress(b"0" * 10_000_000), 1_000_000)
    assert e.value.status == 413
    with pytest.raises(ApiError):
        decompress_capped(b"\x1f\x8b garbage", 1000)


def test_strict_json():
    assert strict_json_loads(b'{"a": 9007199254740991, "b": -9007199254740991, "c": 1.5}')["a"] == 2 ** 53 - 1
    for bad in (b'{"a": 9007199254740992}', b'{"a": NaN}', b'{"a": -Infinity}', b"[" * 100000,
                b'{"a": 1' + b"0" * 5000 + b"}", b"\xff\xfe"):
        with pytest.raises(ResultRejected):
            strict_json_loads(bad)


def test_parse_envelope_sanitizes_sandbox_summary():
    env = {"version": 1, "status": "timeout", "trace": None, "sandbox": {
        "verdict": "timeout", "wall_s": 30.1, "output_issues": {"x": "y"}, "evil": "z", "cgroup": "v2" * 100}}
    p = parse_envelope(json.dumps(env).encode())
    assert p.sandbox == {"verdict": "timeout", "wall_s": 30.1}
    assert p.trace is None and p.program_stdout == ""


@pytest.mark.anyio
async def test_rate_limiter_falls_back_to_memory_when_valkey_is_down():
    class Down:
        async def get(self, *_):
            raise ConnectionError("down")

        def pipeline(self, **_):
            raise ConnectionError("down")

    rl = RateLimiter(Down())
    hits = [await rl.hit("s", "id", 2, 60, now=1000.0) for _ in range(3)]
    assert [h.allowed for h in hits] == [True, True, False]
    assert 0 < hits[-1].retry_after <= 60


@pytest.fixture
def anyio_backend():
    return "asyncio"
