"""Tín hiệu đánh thức giữa các tiến trình API qua Valkey pub/sub."""
from __future__ import annotations

import asyncio
import logging
import time

import pytest

from conftest import VK_URL, Harness

pytestmark = pytest.mark.anyio


async def test_listener_survives_quiet_channel_and_wakes_cross_process(harness: Harness, caplog):
    """Kênh im lặng lâu hơn socket_timeout mặc định của thư viện (5 s) không được làm rớt kết
    nối nghe (lỗi từng gặp trên CI: cảnh báo kết nối lại mỗi vài giây, mất tin trong lúc đó)."""
    import valkey.asyncio as va
    caplog.set_level(logging.WARNING, logger="cpviz_api.events")
    await asyncio.sleep(6.5)
    other_process = va.from_url(VK_URL)
    waiter = asyncio.create_task(harness.ctx.hub.wait_run("run-x", 5))
    await asyncio.sleep(0.2)
    t0 = time.monotonic()
    await other_process.publish("cpviz:runs", "run-x")
    await waiter
    await other_process.aclose()
    assert time.monotonic() - t0 < 2.0
    assert not [r for r in caplog.records if "pub/sub" in r.getMessage()]


async def test_job_signal_wakes_lease_waiters(harness: Harness):
    t0 = time.monotonic()
    waiter = asyncio.create_task(harness.ctx.hub.wait_job(5))
    await asyncio.sleep(0.1)
    await harness.ctx.hub.job_available()
    await waiter
    assert time.monotonic() - t0 < 1.0
