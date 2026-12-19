"""按配置条目独立的总线请求调度器."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
import logging
import time

from .const import (
    DEVICE_FRAME_MIN_INTERVAL,
    DEVICE_FRAME_MIN_INTERVAL_TCP,
    DEVICE_RESPONSE_TIMEOUT,
)
from .models import ChintBusMessage

_LOGGER = logging.getLogger(__name__)

PRIORITY_HIGH = 0
PRIORITY_NORMAL = 1

CompleteCallback = Callable[[bool, int | None], None]
SendCallback = Callable[[bytes], Awaitable[bool]]


@dataclass(order=True)
class BusRequest:
    """总线请求."""

    priority: int
    seq: int
    frame: bytes = field(compare=False)
    subnet: int = field(compare=False)
    addr: int = field(compare=False)
    func: int = field(compare=False)
    timeout: float = field(compare=False, default=DEVICE_RESPONSE_TIMEOUT)
    retries: int = field(compare=False, default=0)
    expect_response: bool = field(compare=False, default=True)
    on_complete: CompleteCallback | None = field(compare=False, default=None)
    key: tuple | None = field(compare=False, default=None)
    cancelled: bool = field(compare=False, default=False)


class EntryBusScheduler:
    """单个条目的总线调度器，同一时刻只允许一个请求在途."""

    def __init__(
        self,
        entry_id: str,
        send_func: SendCallback,
        baud_rate: int | None = None,
    ) -> None:
        self.__entry_id = entry_id
        self.__send_func = send_func
        self.__queue: asyncio.PriorityQueue[BusRequest] = asyncio.PriorityQueue()
        self.__seq = 0
        self.__pending_keys: set[tuple] = set()
        self.__worker: asyncio.Task[None] | None = None
        self.__inflight: BusRequest | None = None
        self.__response_event = asyncio.Event()
        self.__response_msg: ChintBusMessage | None = None
        self.__next_send_time = 0.0
        self.__closed = False
        self.__min_interval = self.__calc_min_interval(baud_rate)

    @staticmethod
    def __calc_min_interval(baud_rate: int | None) -> float:
        if baud_rate is None or baud_rate <= 0:
            return DEVICE_FRAME_MIN_INTERVAL_TCP
        # 3.5 个字符静默时间（8N1 每字符 10 bit）再加余量
        silence = 3.5 * 10.0 / baud_rate
        return max(DEVICE_FRAME_MIN_INTERVAL, silence + 0.005)

    @property
    def entry_id(self) -> str:
        """条目 id."""
        return self.__entry_id

    def start(self) -> None:
        """启动调度 worker."""
        if self.__worker is None and not self.__closed:
            self.__worker = asyncio.create_task(self.__worker_loop())

    def submit(
        self,
        frame: bytes,
        subnet: int,
        addr: int,
        func: int,
        priority: int = PRIORITY_NORMAL,
        timeout: float = DEVICE_RESPONSE_TIMEOUT,
        retries: int = 0,
        expect_response: bool = True,
        on_complete: CompleteCallback | None = None,
        key: tuple | None = None,
    ) -> bool:
        """提交请求到本条目队列."""
        if self.__closed:
            return False

        if key is not None and key in self.__pending_keys:
            return False

        self.__seq += 1
        request = BusRequest(
            priority=priority,
            seq=self.__seq,
            frame=bytes(frame),
            subnet=subnet,
            addr=addr,
            func=func,
            timeout=timeout,
            retries=retries,
            expect_response=expect_response,
            on_complete=on_complete,
            key=key,
        )
        if key is not None:
            self.__pending_keys.add(key)
        self.__queue.put_nowait(request)
        return True

    def __release_key(self, request: BusRequest) -> None:
        if request.key is not None:
            self.__pending_keys.discard(request.key)

    def handle_response(self, msg: ChintBusMessage) -> bool:
        """处理收到的应答，匹配当前在途请求."""
        request = self.__inflight
        if request is None:
            return False
        if (
            msg.subnet != request.subnet
            or msg.addr != request.addr
            or (msg.func & 0x7F) != (request.func & 0x7F)
        ):
            return False
        self.__response_msg = msg
        self.__response_event.set()
        return True

    async def __worker_loop(self) -> None:
        try:
            while not self.__closed:
                request = await self.__queue.get()
                if request.cancelled:
                    self.__release_key(request)
                    continue
                success, exception_code = await self.__execute(request)
                self.__release_key(request)
                if request.on_complete is not None:
                    try:
                        request.on_complete(success, exception_code)
                    except Exception:  # noqa: BLE001
                        _LOGGER.exception("Bus request callback failed")
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Bus scheduler worker failed unexpectedly")

    async def __execute(self, request: BusRequest) -> tuple[bool, int | None]:
        attempts = request.retries + 1 if request.expect_response else 1
        for attempt in range(attempts):
            if self.__closed:
                return False, None

            delay = self.__next_send_time - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)

            try:
                sent = await self.__send_func(request.frame)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Error sending data on bus: %s", err)
                sent = False

            if not sent:
                self.__next_send_time = time.monotonic() + self.__min_interval
                if attempt < attempts - 1:
                    continue
                return False, None

            if not request.expect_response:
                self.__next_send_time = time.monotonic() + self.__min_interval
                return True, None

            self.__inflight = request
            self.__response_msg = None
            self.__response_event.clear()
            try:
                await asyncio.wait_for(
                    self.__response_event.wait(), timeout=request.timeout
                )
                msg = self.__response_msg
                self.__next_send_time = time.monotonic() + self.__min_interval
                if msg is None:
                    success = False
                    exception_code = None
                elif msg.exception_code is not None:
                    success = False
                    exception_code = msg.exception_code
                else:
                    success = True
                    exception_code = None
                return success, exception_code
            except TimeoutError:
                self.__next_send_time = time.monotonic() + self.__min_interval
                if attempt < attempts - 1:
                    continue
                return False, None
            finally:
                self.__inflight = None
                self.__response_event.clear()

        return False, None

    async def close(self) -> None:
        """关闭调度器并取消队列."""
        if self.__closed:
            return
        self.__closed = True

        if self.__inflight is not None:
            self.__response_event.set()

        worker = self.__worker
        self.__worker = None
        if worker is not None:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

        while not self.__queue.empty():
            request = self.__queue.get_nowait()
            if request.cancelled:
                continue
            if request.on_complete is not None:
                try:
                    request.on_complete(False, None)
                except Exception:  # noqa: BLE001
                    _LOGGER.exception("Bus request callback failed")


class BusSchedulerManager:
    """各配置条目调度器管理."""

    def __init__(self) -> None:
        self.__schedulers: dict[str, EntryBusScheduler] = {}

    def create(
        self,
        entry_id: str,
        send_func: SendCallback,
        baud_rate: int | None = None,
    ) -> EntryBusScheduler:
        """创建条目调度器."""
        scheduler = self.__schedulers.get(entry_id)
        if scheduler is not None:
            return scheduler
        scheduler = EntryBusScheduler(entry_id, send_func, baud_rate)
        scheduler.start()
        self.__schedulers[entry_id] = scheduler
        return scheduler

    def get(self, entry_id: str) -> EntryBusScheduler | None:
        """获取条目调度器."""
        return self.__schedulers.get(entry_id)

    def handle_message(self, entry_id: str, msg: ChintBusMessage) -> bool:
        """将消息交给对应条目调度器匹配在途请求."""
        scheduler = self.__schedulers.get(entry_id)
        if scheduler is None:
            return False
        return scheduler.handle_response(msg)

    async def remove_entry(self, entry_id: str) -> None:
        """移除并关闭条目调度器."""
        scheduler = self.__schedulers.pop(entry_id, None)
        if scheduler is not None:
            await scheduler.close()

    async def close_all(self) -> None:
        """关闭所有条目调度器."""
        for entry_id in list(self.__schedulers):
            await self.remove_entry(entry_id)
