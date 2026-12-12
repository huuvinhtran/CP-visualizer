"""Thông báo thay đổi trạng thái giữa các tiến trình API qua Valkey pub/sub.

Hai kênh:
- `cpviz:runs`: payload là ID lượt chạy vừa đổi trạng thái → đánh thức các kết nối SSE đang
  theo dõi lượt đó.
- `cpviz:jobs`: có việc mới trong hàng đợi → đánh thức các long-poll lease của worker.

Đây chỉ là tín hiệu đánh thức; nguồn sự thật luôn là Postgres. Mất tin nhắn (Valkey khởi động
lại) chỉ làm chậm: SSE vẫn hỏi lại DB mỗi vài giây, lease hỏi lại mỗi giây.
"""
from __future__ import annotations

import asyncio
import logging
from collections import defaultdict

log = logging.getLogger("cpviz_api.events")

RUNS_CHANNEL = "cpviz:runs"
JOBS_CHANNEL = "cpviz:jobs"


class EventHub:
    def __init__(self, valkey, pubsub_client=None) -> None:
        """`valkey`: client thường (có socket_timeout) để publish. `pubsub_client`: client riêng
        KHÔNG có socket_timeout để nghe: kênh có thể im lặng hàng phút, socket_timeout sẽ cắt
        kết nối nghe mỗi lần hết hạn."""
        self.valkey = valkey
        self.pubsub_client = pubsub_client or valkey
        self._run_waiters: dict[str, set[asyncio.Event]] = defaultdict(set)
        self._job_waiters: set[asyncio.Event] = set()
        self._task: asyncio.Task | None = None

    # ---------------------------------------------------------------- phát
    async def run_changed(self, *run_ids: str) -> None:
        for rid in run_ids:
            self._wake_run(rid)
            await self._publish(RUNS_CHANNEL, rid)

    async def job_available(self) -> None:
        self._wake_jobs()
        await self._publish(JOBS_CHANNEL, "1")

    async def _publish(self, channel: str, msg: str) -> None:
        try:
            await self.valkey.publish(channel, msg)
        except Exception as e:  # noqa: BLE001
            log.debug("publish %s lỗi: %s", channel, e)

    # ---------------------------------------------------------------- chờ
    async def wait_run(self, run_id: str, timeout: float) -> None:
        ev = asyncio.Event()
        self._run_waiters[run_id].add(ev)
        try:
            await asyncio.wait_for(ev.wait(), timeout)
        except asyncio.TimeoutError:
            pass
        finally:
            ws = self._run_waiters.get(run_id)
            if ws is not None:
                ws.discard(ev)
                if not ws:
                    self._run_waiters.pop(run_id, None)

    async def wait_job(self, timeout: float) -> None:
        ev = asyncio.Event()
        self._job_waiters.add(ev)
        try:
            await asyncio.wait_for(ev.wait(), timeout)
        except asyncio.TimeoutError:
            pass
        finally:
            self._job_waiters.discard(ev)

    def _wake_run(self, run_id: str) -> None:
        for ev in self._run_waiters.get(run_id, ()):
            ev.set()

    def _wake_jobs(self) -> None:
        for ev in list(self._job_waiters):
            ev.set()

    # ---------------------------------------------------------------- nghe
    def start(self) -> None:
        self._task = asyncio.create_task(self._listen(), name="cpviz-event-listener")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        if self.pubsub_client is not self.valkey:
            await self.pubsub_client.aclose()

    async def _listen(self) -> None:
        backoff = 1.0
        while True:
            pubsub = None
            try:
                pubsub = self.pubsub_client.pubsub(ignore_subscribe_messages=True)
                await pubsub.subscribe(RUNS_CHANNEL, JOBS_CHANNEL)
                backoff = 1.0
                async for msg in pubsub.listen():
                    if msg.get("type") != "message":
                        continue
                    ch = msg["channel"]
                    ch = ch.decode() if isinstance(ch, bytes) else ch
                    data = msg["data"]
                    data = data.decode() if isinstance(data, bytes) else str(data)
                    if ch == RUNS_CHANNEL:
                        self._wake_run(data)
                    elif ch == JOBS_CHANNEL:
                        self._wake_jobs()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("mất kết nối pub/sub Valkey (%s), thử lại sau %.0f s", type(e).__name__, backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30.0)
            finally:
                if pubsub is not None:
                    try:
                        await pubsub.aclose()
                    except Exception:  # noqa: BLE001
                        pass
