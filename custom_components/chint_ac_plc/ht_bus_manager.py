"""."""

import os

from homeassistant.core import CALLBACK_TYPE, HomeAssistant

from .ht_serial import HTSerial
from .net.tcp_client import TcpClient


class HTBusEntity:
    """."""

    def __init__(
        self,
        entry_id: str,
        ip: str,
        port: int,
        bus_id: int,
        devices_file: str,
        connect_type: str = "tcp",
        serial_port: str = "",
        check_digit: str = "NONE",
        data_bit: int = 8,
        stop_bit: int = 1,
        baud_rate: int = 9600,
    ) -> None:
        """."""
        self.__entry_id = entry_id
        self.__ip = ip
        self.__port = port
        self.__bus_id = bus_id
        self.__devices_file = devices_file
        self.__connect_type = connect_type
        self.__serial_port = serial_port
        self.__check_digit = check_digit
        self.__data_bit = data_bit
        self.__stop_bit = stop_bit
        self.__baud_rate = baud_rate

    @property
    def connect_type(self) -> str:
        """."""
        return self.__connect_type

    @property
    def serial_port(self) -> str:
        """."""
        return self.__serial_port

    @property
    def check_digit(self) -> str:
        """."""
        return self.__check_digit

    @property
    def data_bit(self) -> int:
        """."""
        return self.__data_bit

    @property
    def stop_bit(self) -> int:
        """."""
        return self.__stop_bit

    @property
    def baud_rate(self) -> int:
        """."""
        return self.__baud_rate

    @property
    def entry_id(self) -> str:
        """."""
        return self.__entry_id

    @property
    def ip(self) -> str:
        """."""
        return self.__ip

    @property
    def port(self) -> int:
        """."""
        return self.__port

    @property
    def bus_id(self) -> int:
        """."""
        return self.__bus_id

    @property
    def file(self) -> str:
        """."""
        return self.__devices_file

    def release(self):
        """."""
        # 删除设备保存文件
        if os.path.exists(self.file):
            os.remove(self.file)

    def ip_port_changed(self, new_ip: str, new_port: int) -> bool:
        """."""
        if self.__ip == new_ip and self.__port == new_port:
            return False

        self.__ip = new_ip
        self.__port = new_port
        return True

    def serial_changed(
        self,
        serial_port: str,
        check_digit: str,
        data_bit: int,
        stop_bit: int,
        baud_rate: int,
    ) -> bool:
        """比较串口参数,不同时更新并返回 True."""
        if (
            self.__serial_port == serial_port
            and self.__check_digit == check_digit
            and self.__data_bit == data_bit
            and self.__stop_bit == stop_bit
            and self.__baud_rate == baud_rate
        ):
            return False

        self.__serial_port = serial_port
        self.__check_digit = check_digit
        self.__data_bit = data_bit
        self.__stop_bit = stop_bit
        self.__baud_rate = baud_rate
        return True


class HTBusManager:
    """."""

    __is_init: bool = False
    __hass: HomeAssistant = None
    __listener: CALLBACK_TYPE = None
    __htbus_entity_map: dict[str, HTBusEntity] = {}
    __htbus_tcp_client_map: dict[str, TcpClient] = {}
    __htbus_serial_map: dict[str, HTSerial] = {}

    @property
    def is_init(self) -> bool:
        """."""
        return self.__is_init

    @property
    def hass(self) -> HomeAssistant:
        """."""
        return self.__hass

    def ensureInitialized(
        self,
        hass: HomeAssistant,
        listener: CALLBACK_TYPE,
    ):
        """."""
        self.__hass = hass
        self.__is_init = True
        self.__listener = listener

    def release(self):
        """."""
        self.__is_init = False
        self.__hass = None
        if self.__listener is not None:
            self.__listener()
        self.__listener = None

    def has_exist_htbus_entity(self, entry_id: str) -> bool:
        """."""
        return entry_id in self.__htbus_entity_map

    def add_htbus_entity(self, client: HTBusEntity):
        """添加HTBusEntity."""
        if client.entry_id in self.__htbus_entity_map:
            return
        self.__htbus_entity_map[client.entry_id] = client

    def remove_htbus_entity(self, entry_id: str):
        """删除HTBusEntity."""
        client = self.__htbus_entity_map.pop(entry_id, None)
        if client is not None:
            client.release()

    def get_htbus_entity(self, entry_id: str) -> HTBusEntity | None:
        """."""
        return self.__htbus_entity_map.get(entry_id)

    def htbus_entity_empty(self) -> bool:
        """HTBusEntity没有了."""
        return len(self.__htbus_entity_map) == 0

    def check_ip_port_changed(self, entry_id: str, new_ip: str, new_port: int) -> bool:
        """."""
        client = self.__htbus_entity_map.get(entry_id)
        if client is not None:
            return client.ip_port_changed(new_ip, new_port)
        return False

    def check_serial_changed(
        self,
        entry_id: str,
        serial_port: str,
        check_digit: str,
        data_bit: int,
        stop_bit: int,
        baud_rate: int,
    ) -> bool:
        """."""
        client = self.__htbus_entity_map.get(entry_id)
        if client is not None:
            return client.serial_changed(
                serial_port, check_digit, data_bit, stop_bit, baud_rate
            )
        return False

    def get_htbus_tcp_client(self, entry_id: str) -> TcpClient | None:
        """获取HTBusTcpClient对象."""
        return self.__htbus_tcp_client_map.get(entry_id)

    def add_htbus_tcp_client(self, entry_id: str, client: TcpClient):
        """添加HTBusTcpClient."""
        if entry_id in self.__htbus_tcp_client_map:
            return
        self.__htbus_tcp_client_map[entry_id] = client

    def remove_htbus_tcp_client(self, entry_id: str):
        """删除HTBusTcpClient."""
        client = self.__htbus_tcp_client_map.pop(entry_id, None)
        if client is not None:
            client.async_disConnect()
            client.release()

    def close_all_htbus_tcp_client(self):
        """关闭所有HTBusTcpClient."""
        for client in self.__htbus_tcp_client_map.values():
            client.async_disConnect()
            client.release()

    def get_bus_id_by_entry_id(self, entry_id: str) -> int | None:
        """获取总ID."""
        entry = self.get_htbus_entity(entry_id)
        if entry is None:
            return None
        return entry.bus_id

    def get_htbus_serial(self, entry_id: str) -> HTSerial | None:
        """获取HTSerial对象."""
        return self.__htbus_serial_map.get(entry_id)

    def add_htbus_serial(self, entry_id: str, client: HTSerial):
        """添加HTSerial."""
        if entry_id in self.__htbus_serial_map:
            return
        self.__htbus_serial_map[entry_id] = client

    async def async_remove_htbus_serial(self, entry_id: str):
        """删除HTSerial."""
        client = self.__htbus_serial_map.pop(entry_id, None)
        if client is not None:
            await client.async_close()

    async def close_all_htbus_serial(self, wait: bool = True):
        """关闭所有串口."""
        for client in self.__htbus_serial_map.values():
            await client.async_close(wait)
