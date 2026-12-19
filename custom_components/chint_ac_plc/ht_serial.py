"""串口管理：同一时间只允许打开一个串口."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import suppress
import logging
from typing import Any

from serialx import (
    Parity,
    PinState,
    SerialException,
    SerialPortInfo,
    StopBits,
    list_serial_ports,
    open_serial_connection,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_BAUDRATE = 9600
DEFAULT_BYTESIZE = 8
READ_CHUNK_SIZE = 1024
CLOSE_TIMEOUT = 2

ReceiveCallback = Callable[[str, bytes], None]


class HTSerialError(Exception):
    """串口操作异常."""


class HTSerialPortAlreadyOpenError(HTSerialError):
    """已有串口处于打开状态."""


class HTSerialManager:
    """串口管理器,提供串口枚举."""

    @staticmethod
    async def async_list_ports() -> list[SerialPortInfo]:
        """获取系统中所有串口."""
        loop = asyncio.get_running_loop()
        return list(await loop.run_in_executor(None, list_serial_ports))

    @staticmethod
    def convert_stop_bits(stop_bits: int) -> StopBits:
        """."""
        if stop_bits == 1:
            return StopBits.ONE

        return StopBits.TWO

    @staticmethod
    def convert_check_digit(check_digit: str) -> Parity:
        """."""
        check = Parity.NONE
        if check_digit == "NONE":
            check = Parity.NONE
        elif check_digit == "ODD":
            check = Parity.ODD
        elif check_digit == "EVEN":
            check = Parity.EVEN
        elif check_digit == "MARK":
            check = Parity.MARK
        elif check_digit == "SPACE":
            check = Parity.SPACE

        return check


class HTSerial:
    """单个串口,同一时间只允许一个串口打开."""

    def __init__(
        self, id: str, receive_callback: ReceiveCallback | None = None
    ) -> None:
        """初始化串口."""
        self.__id = id
        self.__receive_callback = receive_callback
        self.__reader: Any = None
        self.__writer: Any = None
        self.__read_task: asyncio.Task[None] | None = None
        self.__port: str | None = None
        self.__open_lock = asyncio.Lock()
        self.__send_lock = asyncio.Lock()

    @property
    def id(self) -> str:
        """串口实例 id."""
        return self.__id

    @property
    def is_open(self) -> bool:
        """串口是否已打开."""
        return self.__writer is not None

    @property
    def port(self) -> str | None:
        """当前打开的串口名."""
        return self.__port

    def set_receive_callback(self, callback: ReceiveCallback | None) -> None:
        """设置接收数据回调."""
        self.__receive_callback = callback

    async def async_open(
        self,
        port: str,
        *,
        baudrate: int = DEFAULT_BAUDRATE,
        bytesize: int = DEFAULT_BYTESIZE,
        parity: Parity = Parity.NONE,
        stopbits: StopBits = StopBits.ONE,
        xonxoff: bool = False,
        rtscts: bool = False,
        dsrdtr: bool = False,
    ) -> None:
        """打开串口,已打开时抛出 HTSerialPortAlreadyOpenError."""
        async with self.__open_lock:
            if self.is_open:
                raise HTSerialPortAlreadyOpenError(
                    f"串口 {self.__port} 已打开，请先关闭"
                )

            reader, writer = await open_serial_connection(
                url=port,
                baudrate=baudrate,
                bytesize=bytesize,
                parity=parity,
                stopbits=stopbits,
                xonxoff=xonxoff,
                rtscts=rtscts,
                dsrdtr=dsrdtr,
                dtr_on_open=PinState.UNDEFINED,
                rts_on_open=PinState.UNDEFINED,
                dtr_on_close=PinState.UNDEFINED,
                rts_on_close=PinState.UNDEFINED,
            )
            self.__reader = reader
            self.__writer = writer
            self.__port = port
            self.__read_task = asyncio.create_task(self.__read_loop())

    async def async_close(self, wait: bool = True) -> None:
        """关闭串口,未打开时不做任何操作."""
        async with self.__open_lock:
            task = self.__read_task
            writer = self.__writer
            self.__read_task = None
            self.__reader = None
            self.__writer = None
            self.__port = None

            if task is not None and task is not asyncio.current_task():
                task.cancel()
                if wait:
                    with suppress(asyncio.CancelledError):
                        await task

            if writer is not None:
                writer.close()
                if wait:
                    with suppress(OSError, SerialException, TimeoutError):
                        await asyncio.wait_for(
                            writer.wait_closed(), timeout=CLOSE_TIMEOUT
                        )

    async def async_send(self, data: bytes, delay: float = 0) -> None:
        """发送数据,未打开时抛出 HTSerialError."""
        async with self.__send_lock:
            if self.__writer is None:
                raise HTSerialError("串口未打开")
            self.__writer.write(data)
            await self.__writer.drain()
            if delay > 0:
                await asyncio.sleep(delay)

    async def __read_loop(self) -> None:
        reader = self.__reader
        port = self.__port
        try:
            while True:
                data = await reader.read(READ_CHUNK_SIZE)
                if not data:
                    break

                callback = self.__receive_callback
                if callback is None:
                    continue
                try:
                    callback(self.__id, data)
                except Exception:
                    _LOGGER.exception("串口 %s 数据回调异常", port)
        except asyncio.CancelledError:
            raise
        except (OSError, SerialException) as err:
            _LOGGER.warning("串口 %s 读取失败: %s", port, err)
        finally:
            # 因错误或 EOF 退出时由读循环自己清理;async_close 取消时已清理
            if self.__read_task is asyncio.current_task():
                writer = self.__writer
                self.__read_task = None
                self.__reader = None
                self.__writer = None
                self.__port = None
                if writer is not None:
                    writer.close()
                    with suppress(OSError, SerialException, TimeoutError):
                        await asyncio.wait_for(
                            writer.wait_closed(), timeout=CLOSE_TIMEOUT
                        )
