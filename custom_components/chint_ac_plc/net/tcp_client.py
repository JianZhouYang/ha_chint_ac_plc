"""TCP Client."""

import asyncio
from enum import Enum
import logging
import socket

_LOGGER = logging.getLogger(__name__)


class TcpClientStatus(Enum):
    """."""

    # 开始连接
    START = 0

    # 已连接
    CONNECTED = 1

    # 已断开
    DISCONNECT = 2


class TcpClient:
    def __init__(
        self,
        reveive_callback=None,
        name: str = "",
        status_callback=None,
    ):
        self.__reveive_callback = reveive_callback
        self.__name = name
        self.__status_callback = status_callback
        self._isConnect = False
        self.__is_reconnect = True
        self._host = None
        self._port = None
        self._socket = None
        self.__loop = None
        self.__task = None
        self.__async_lock = asyncio.Lock()

    def is_connect(self) -> bool:
        """是否已连接."""
        return self._isConnect

    def async_connect(
        self,
        host: str,
        port: int,
        is_reconnect: bool = True,
    ):
        """开始连接."""
        self._host = host
        self._port = port
        self.__is_reconnect = is_reconnect
        self.__task = asyncio.create_task(self.__connect_server())

    def async_disConnect(self):
        """断开连接."""
        self.__is_reconnect = False
        self._isConnect = False
        try:
            self._socket.shutdown(socket.SHUT_RDWR)
        except OSError as e:
            print(e)

        if self.__task is not None:
            self.__task.cancel()

        if self.__status_callback is not None:
            self.__status_callback(
                self.__name,
                f"{self._host}:{self._port}",
                TcpClientStatus.DISCONNECT,
            )
        # _LOGGER.info(
        #     "Tcp client %s  %s DisConnect",
        #     self.__name,
        #     f"{self._host}:{self._port}",
        # )

    def release(self):
        """."""
        self.__reveive_callback = None
        self._host = None
        self._port = None
        self.__loop = None
        self.__task = None
        # _LOGGER.info(
        #     "Tcp client %s  %s Release",
        #     self.__name,
        #     f"{self._host}:{self._port}",
        # )

    async def async_send(self, data: bytes, delay: float = 0):
        """发送数据."""
        if self._isConnect:
            async with self.__async_lock:
                await self.__loop.sock_sendall(self._socket, data)
                if delay > 0:
                    await asyncio.sleep(delay)

    async def __connect_server(self):
        # _LOGGER.info(
        #     "Tcp client %s  %s Connect Start",
        #     self.__name,
        #     f"{self._host}:{self._port}",
        # )

        if self.__status_callback is not None:
            self.__status_callback(
                self.__name,
                f"{self._host}:{self._port}",
                TcpClientStatus.START,
            )

        self.__loop = asyncio.get_event_loop()
        while True:
            try:
                # _LOGGER.info(
                #     "Tcp client %s  %s Connecting",
                #     self.__name,
                #     f"{self._host}:{self._port}",
                # )
                self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self._socket.settimeout(5)
                self._socket.setblocking(False)

                await self.__loop.sock_connect(self._socket, (self._host, self._port))
                self._isConnect = True
                # _LOGGER.info(
                #     "Tcp client %s  %s Connect Success",
                #     self.__name,
                #     f"{self._host}:{self._port}",
                # )

                if self.__status_callback is not None:
                    self.__status_callback(
                        self.__name,
                        f"{self._host}:{self._port}",
                        TcpClientStatus.CONNECTED,
                    )

                while True:
                    try:
                        data = await self.__loop.sock_recv(self._socket, 1024)
                        if data:
                            if self.__reveive_callback is not None:
                                self.__reveive_callback(
                                    self.__name, f"{self._host}:{self._port}", data
                                )
                        else:
                            # print("Tcp client no data receive")
                            break
                    except TimeoutError:
                        # print("Tcp client read timeout")
                        continue
                    except (asyncio.CancelledError, Exception) as e:
                        # print(f"Tcp client read error:{e!s}")
                        break

                self._socket.close()
                self._isConnect = False
                if not self.__is_reconnect:
                    break

                # _LOGGER.info(
                #     "Tcp client %s  %s reconnect after 5s",
                #     self.__name,
                #     f"{self._host}:{self._port}",
                # )
                try:
                    await asyncio.sleep(5)
                except (asyncio.CancelledError, Exception):
                    break
            except (asyncio.CancelledError, Exception) as e:
                self._socket.close()
                self._isConnect = False
                # _LOGGER.info(
                #     "Tcp client connect %s:%d fail. %s", self._host, self._port, str(e)
                # )

                if not self.__is_reconnect:
                    break

                # _LOGGER.info(
                #     "Tcp client %s  %s reconnect after 5s",
                #     self.__name,
                #     f"{self._host}:{self._port}",
                # )
                try:
                    await asyncio.sleep(5)
                except (asyncio.CancelledError, Exception):
                    break

        # _LOGGER.info(
        #     "Tcp client %s  %s connect finish",
        #     self.__name,
        #     f"{self._host}:{self._port}",
        # )
