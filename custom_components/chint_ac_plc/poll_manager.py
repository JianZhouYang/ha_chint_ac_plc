"""设备状态轮询管理（按配置条目隔离）."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import logging
import time

from .bus_scheduler import PRIORITY_NORMAL, EntryBusScheduler
from .const import (
    DEVICE_POLL_DEFAULT_INTERVAL,
    DEVICE_POLL_DURATION_FACTOR,
    DEVICE_POLL_ESTIMATED_REQUEST_TIME,
    DEVICE_POLL_MAX_INTERVAL,
    DEVICE_POLL_MIN_INTERVAL,
    DEVICE_POLL_RETRY_COUNT,
    DEVICE_RESPONSE_TIMEOUT,
    DEVICE_STATE_POLL_ENABLED,
)
from .ht_device import HTBusDevice
from .ht_protocol import HTProtocol
from .models import CHINT_BUS_FUNC_READ

_LOGGER = logging.getLogger(__name__)

# 设备型号 -> [(起始寄存器, 数量), ...]
DEVICE_POLL_REGISTER_MAP: dict[int, list[tuple[int, int]]] = {}

for _model in (
    0x0101,
    0x0102,
    0x0103,
    0x0104,
    0x0105,
    0x0108,
    0x0109,
    0x010A,
    0x010B,
    0x010C,
    0x010D,
    0x010E,
    0x010F,
):
    # 亮度、色温、调光时间
    DEVICE_POLL_REGISTER_MAP[_model] = [(0x0020, 3)]

# 继电器模块：按通道数读取通道状态
DEVICE_POLL_REGISTER_MAP[0x0301] = [(0x0030, 2)]
DEVICE_POLL_REGISTER_MAP[0x0302] = [(0x0030, 1)]
# 带人感/光照的继电器模块：通道状态 + 人感/光照
DEVICE_POLL_REGISTER_MAP[0x0303] = [(0x0030, 1), (0x003A, 2)]

# 带继电器的开关面板：读取 2 路继电器通道状态
for _model in (0x0202, 0x0204, 0x0206):
    DEVICE_POLL_REGISTER_MAP[_model] = [(0x0040, 2)]

# 不需要轮询的已知型号（群组调光、纯场景面板、人体感应器）
KNOWN_NO_POLL_MODELS = {
    0x0100,
    0x0201,
    0x0203,
    0x0205,
    0x0401,
    0x0402,
}


class _PollDevice:
    """单个设备的轮询信息."""

    def __init__(
        self,
        entry_id: str,
        addr: int,
        model: int,
        subnet: int,
        blocks: list[tuple[int, int]],
    ) -> None:
        self.entry_id = entry_id
        self.addr = addr
        self.model = model
        self.subnet = subnet
        self.blocks = blocks


class EntryPoller:
    """单个配置条目的设备轮询器."""

    def __init__(
        self,
        entry_id: str,
        scheduler: EntryBusScheduler,
        devices: list[HTBusDevice],
        poll_enabled: bool = DEVICE_STATE_POLL_ENABLED,
        min_interval: float = DEVICE_POLL_DEFAULT_INTERVAL,
    ) -> None:
        self.__entry_id = entry_id
        self.__scheduler = scheduler
        self.__devices: dict[int, _PollDevice] = {}
        self.__task: asyncio.Task[None] | None = None
        self.__stopped = False
        self.__round_done = asyncio.Event()
        self.__round_pending = 0
        self.__poll_enabled = poll_enabled
        self.__min_interval = max(1.0, float(min_interval))
        self.__max_interval = max(DEVICE_POLL_MAX_INTERVAL, self.__min_interval)

        for device in devices:
            blocks = DEVICE_POLL_REGISTER_MAP.get(device.model)
            if not blocks:
                if device.model not in KNOWN_NO_POLL_MODELS:
                    # _LOGGER.warning(
                    #     "Device model 0x%04X has no poll registers configured, "
                    #     "skipping polling",
                    #     device.model,
                    # )
                    pass
                continue
            self.__devices[device.addr] = _PollDevice(
                entry_id,
                device.addr,
                device.model,
                device.bus_id,
                blocks,
            )

        self.__poll_interval = self.__calc_initial_interval()

    def __calc_initial_interval(self) -> float:
        request_count = sum(len(device.blocks) for device in self.__devices.values())
        estimated_interval = request_count * DEVICE_POLL_ESTIMATED_REQUEST_TIME
        return max(
            self.__min_interval,
            min(self.__max_interval, estimated_interval),
        )

    @property
    def entry_id(self) -> str:
        """条目 id."""
        return self.__entry_id

    def start(self) -> None:
        """启动轮询任务."""
        if not self.__poll_enabled:
            _LOGGER.info("Device state polling is disabled, skipping poller start")
            return
        if not self.__devices or self.__task is not None:
            return
        self.__stopped = False
        self.__task = asyncio.create_task(self.__poll_loop())

    async def reconfigure(self, poll_enabled: bool, min_interval: float) -> None:
        """更新轮询开启状态与最小轮询周期."""
        new_min_interval = max(1.0, float(min_interval))
        if (
            self.__poll_enabled == poll_enabled
            and abs(self.__min_interval - new_min_interval) < 1e-6
        ):
            return
        await self.stop()
        self.__poll_enabled = poll_enabled
        self.__min_interval = new_min_interval
        self.__max_interval = max(DEVICE_POLL_MAX_INTERVAL, self.__min_interval)
        self.__poll_interval = self.__calc_initial_interval()
        self.start()

    def __submit_device(
        self, device: _PollDevice, priority: int, round_complete: bool = False
    ) -> int:
        submitted = 0
        for start_register, count in device.blocks:
            frame = HTProtocol.get_read_registers_data(
                device.addr, start_register, count, device.subnet
            )
            if frame is None:
                continue
            key = (device.addr, CHINT_BUS_FUNC_READ, start_register, count)

            on_complete = None
            if round_complete:
                on_complete = lambda success, _exc, addr=device.addr: (
                    self.__on_round_block_complete(addr, success)
                )

            ok = self.__scheduler.submit(
                frame=bytes(frame),
                subnet=device.subnet,
                addr=device.addr,
                func=CHINT_BUS_FUNC_READ,
                priority=priority,
                timeout=DEVICE_RESPONSE_TIMEOUT,
                retries=DEVICE_POLL_RETRY_COUNT,
                on_complete=on_complete,
                key=key,
            )
            if ok:
                submitted += 1
        return submitted

    def __on_round_block_complete(self, addr: int, success: bool) -> None:
        if not success:
            # _LOGGER.warning(
            #     "Device [%s:%d] poll round failed, skipping round",
            #     self.__entry_id,
            #     addr,
            # )
            pass
        self.__round_pending = max(0, self.__round_pending - 1)
        if self.__round_pending == 0:
            self.__round_done.set()

    async def __poll_loop(self) -> None:
        try:
            round_index = 0
            next_round_time = time.monotonic()
            while not self.__stopped:
                wait = next_round_time - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                if self.__stopped:
                    break

                round_index += 1
                start_time = time.monotonic()
                next_round_time = start_time + self.__poll_interval
                # _LOGGER.info(
                #     "[%s] Poll round %d started, devices=%d",
                #     self.__entry_id,
                #     round_index,
                #     len(self.__devices),
                # )

                self.__round_done.clear()
                self.__round_pending = 0
                for device in self.__devices.values():
                    self.__round_pending += self.__submit_device(
                        device, PRIORITY_NORMAL, round_complete=True
                    )

                if self.__round_pending > 0:
                    await self.__round_done.wait()

                elapsed = time.monotonic() - start_time
                target_interval = max(
                    self.__min_interval,
                    min(
                        self.__max_interval,
                        elapsed * DEVICE_POLL_DURATION_FACTOR,
                    ),
                )
                smoothed_interval = (self.__poll_interval + target_interval) / 2
                self.__poll_interval = max(
                    elapsed,
                    min(self.__max_interval, smoothed_interval),
                )
                now = time.monotonic()
                if elapsed >= self.__poll_interval:
                    next_round_time = now + self.__min_interval
                else:
                    next_round_time = start_time + self.__poll_interval
                _LOGGER.info(
                    "[%s] Poll round %d finished, devices=%d, elapsed=%.3fs, "
                    "next interval=%.2fs",
                    self.__entry_id,
                    round_index,
                    len(self.__devices),
                    elapsed,
                    self.__poll_interval,
                )
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Device poll task failed unexpectedly")

    async def stop(self) -> None:
        """停止轮询任务."""
        self.__stopped = True
        task = self.__task
        self.__task = None
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


class DevicePollManager:
    """各配置条目轮询器管理."""

    def __init__(self) -> None:
        self.__pollers: dict[str, EntryPoller] = {}

    async def start_entry(
        self,
        entry_id: str,
        scheduler: EntryBusScheduler,
        devices: list[HTBusDevice],
        poll_enabled: bool = DEVICE_STATE_POLL_ENABLED,
        poll_interval: float = DEVICE_POLL_DEFAULT_INTERVAL,
    ) -> None:
        """启动条目设备轮询（重复调用时替换旧轮询器）."""
        old_poller = self.__pollers.pop(entry_id, None)
        if old_poller is not None:
            await old_poller.stop()
        poller = EntryPoller(
            entry_id,
            scheduler,
            devices,
            poll_enabled,
            poll_interval,
        )
        self.__pollers[entry_id] = poller
        poller.start()

    async def reconfigure_entry(
        self, entry_id: str, poll_enabled: bool, poll_interval: float
    ) -> None:
        """更新条目轮询配置."""
        poller = self.__pollers.get(entry_id)
        if poller is None:
            return
        await poller.reconfigure(poll_enabled, poll_interval)

    async def remove_entry(self, entry_id: str) -> None:
        """停止并移除条目轮询器."""
        poller = self.__pollers.pop(entry_id, None)
        if poller is not None:
            await poller.stop()

    async def stop_all(self) -> None:
        """停止所有条目轮询器."""
        for entry_id in list(self.__pollers):
            await self.remove_entry(entry_id)
