"""消息定义."""

import logging
import struct

_LOGGER = logging.getLogger(__name__)

# +++++++++++++++++++++++PC与HTBus集成交互消息定义 START ++++++++++++++++++++++++++++++++++++++++++++++

# pc端与htbus集成交互消息固定长度(不包括载荷数据)
PC_MESSAGE_FIXED_SIZE = 12

# 消息类型为请求
PC_MESSAGE_TYPE_REQUEST = 0
PC_MESSAGE_TYPE_REPONSE = 1

# 获取tcp服务连接地址
PC_MESSAGE_TYPE_GET_TCP_SERVER = 0
# 添加设备
PC_MESSAGE_TYPE_ADD_DEVICE = 1
# 清空设备
PC_MESSAGE_TYPE_CLEAR_DEVICE = 2
# 获取网关信息
PC_MESSAGE_TYPE_GET_GATE_INFO = 3
# 获取条目设备列表
PC_MESSAGE_TYPE_GET_DEVICES = 4
# 删除条目设备
PC_MESSAGE_TYPE_DELETE_DEVICES = 5


class PCMessage:
    """pc端与hbus集成交互消息定义."""

    # AA BB 00 01 00 00 00 80 00 00 00 01
    def __init__(
        self,
        magic: int,
        version: int,
        cmd: int,
        type: int,
        payload: int,
        seq: int,
        data: bytes,
    ) -> None:
        self.magic = magic  # uint16_t 固定消息头
        self.version = version  # uint16_t 消息版本
        self.cmd = cmd  # uint8_t 消息指令
        self.type = type  # uint8_t 消息类型
        self.payload = payload  # uint16_t 消息荷载
        self.seq = seq  # uint32_t 消息序列号
        self.data = data  # 数据

    def convert_to_bytes(self) -> bytes:
        """转换成字节数组."""
        return (
            struct.pack(
                "!HHBBHI",
                self.magic,
                self.version,
                self.cmd,
                self.type,
                self.payload,
                self.seq,
            )
            + self.data
        )

    @staticmethod
    def create(
        cmd: int,
        type: int,
        payload: int,
        seq: int,
        data: bytes,
    ):
        """."""
        return PCMessage(0xAABB, 1, cmd, type, payload, seq, data)

    @staticmethod
    def parse(data: bytes):
        """."""
        headData = data[0:PC_MESSAGE_FIXED_SIZE]
        packed_data = struct.unpack("!HHBBHI", headData)

        return PCMessage(
            packed_data[0],
            packed_data[1],
            packed_data[2],
            packed_data[3],
            packed_data[4],
            packed_data[5],
            data[PC_MESSAGE_FIXED_SIZE : len(data)],
        )


class PCReplyMessage:
    """."""

    def __init__(self, result: int) -> None:
        self.__result = result

    def convert_to_bytes(self) -> bytes:
        """转换成字节数组."""
        return struct.pack("!B", self.__result)


class PCAddDevicesMessage:
    """."""

    def __init__(self, entry_id: str, jsonStr: str) -> None:
        self.config_entry_id = entry_id
        self.jsonStr = jsonStr

    @staticmethod
    def parse(data: bytes):
        """."""
        total = len(data)
        entryIdBuf = data[0:26]
        entryId = entryIdBuf.decode("utf-8")

        jsonStr = ""
        if total > 26:
            buf = data[26:]
            jsonStr = buf.decode("utf-8")
        return PCAddDevicesMessage(entryId, jsonStr)


class PCGetDevicesMessage:
    """."""

    def __init__(self, entry_id: str) -> None:
        self.config_entry_id = entry_id

    @staticmethod
    def parse(data: bytes):
        """."""
        entryId = data[0:26].decode("utf-8")
        return PCGetDevicesMessage(entryId)


class PCDeleteDevicesMessage:
    """."""

    def __init__(self, entry_id: str, jsonStr: str) -> None:
        self.config_entry_id = entry_id
        self.jsonStr = jsonStr

    @staticmethod
    def parse(data: bytes):
        """."""
        entryId = data[0:26].decode("utf-8")

        jsonStr = ""
        if len(data) > 26:
            jsonStr = data[26:].decode("utf-8")
        return PCDeleteDevicesMessage(entryId, jsonStr)


def create_def_pc_reply_message_data(cmd: int, seq: int, result: int) -> bytes:
    """创建默认回复字节数组."""
    return PCMessage.create(
        cmd,
        PC_MESSAGE_TYPE_REPONSE,
        1,
        seq,
        PCReplyMessage(result).convert_to_bytes(),
    ).convert_to_bytes()


def create_pc_reply_message_data(cmd: int, seq: int, data: bytes) -> bytes:
    """."""
    return PCMessage.create(
        cmd,
        PC_MESSAGE_TYPE_REPONSE,
        len(data),
        seq,
        data,
    ).convert_to_bytes()


# +++++++++++++++++++++++PC与HTBus集成交互消息定义 END ++++++++++++++++++++++++++++++++++++++++++++++


# +++++++++++++++++++++++HTBus与HTBus集成交互消息定义 START ++++++++++++++++++++++++++++++++++++++++++++++

BUS_MESSAGE_FIXED_SIZE = 6

# 请求(必须应答)
BUS_MSG_TYPE_REQUEST = 0
# 应答(对应请求)
BUS_MSG_TYPE_RESPONSE = 1
# 通知(无需应答)
BUS_MSG_TYPE_NOTICE = 2


# 类Modbus协议主动上报功能码
CHINT_BUS_FUNC_REPORT = 0x04
# 类Modbus协议读寄存器功能码
CHINT_BUS_FUNC_READ = 0x03
# 类Modbus协议写单个寄存器(设备地址)
CHINT_BUS_FUNC_WRITE_SINGLE = 0x06
# 类Modbus协议写多个寄存器(设备地址)
CHINT_BUS_FUNC_WRITE_MULTIPLE = 0x10
# 类Modbus协议写单个寄存器(组地址)
CHINT_BUS_FUNC_WRITE_SINGLE_GROUP = 0x16
# 类Modbus协议写多个寄存器(组地址)
CHINT_BUS_FUNC_WRITE_MULTIPLE_GROUP = 0x20


class ChintRegisterValue:
    """类Modbus协议寄存器项(2字节寄存器地址+2字节值)."""

    def __init__(self, register: int, value: int) -> None:
        self.register = register
        self.value = value

    @staticmethod
    def parse(data: bytes):
        """."""
        register, value = struct.unpack("!HH", data[0:4])
        return ChintRegisterValue(register, value)


class ChintBusMessage:
    """类Modbus协议消息."""

    def __init__(
        self,
        subnet: int,
        addr: int,
        func: int,
        data: bytes = b"",
        items: list[ChintRegisterValue] | None = None,
        exception_code: int | None = None,
    ) -> None:
        self.subnet = subnet
        self.addr = addr
        self.func = func
        self.data = data
        self.items = items if items is not None else []
        self.exception_code = exception_code


# +++++++++++++++++++++++HTBus与HTBus集成交互消息定义 END ++++++++++++++++++++++++++++++++++++++++++++++


# +++++++++++++++++++++++Multicast消息定义 START ++++++++++++++++++++++++++++++++++++++++++++++


class HAEntity:
    """."""

    def __init__(
        self,
        config_entry_id: str,
        ip: str,
        port: int,
        bus_id: int,
        name: str,
    ) -> None:
        self.__config_entry_id = config_entry_id
        self.__ip = ip
        self.__port = port
        self.__bus_id = bus_id
        self.__name = name

    def convert_to_bytes(self) -> bytes:
        """."""
        name_bytes = self.__name.encode()
        strArray = self.__ip.split(".")
        return (
            struct.pack(
                "!26sBBBBHBB",
                self.__config_entry_id.encode(),
                int(strArray[0]),
                int(strArray[1]),
                int(strArray[2]),
                int(strArray[3]),
                self.__port,
                self.__bus_id,
                len(name_bytes),
            )
            + name_bytes
        )


class HTBusIntegrationInfo:
    """集成信息."""

    def __init__(
        self,
        device_type: int,
        ip: str,
        port: int,
        major: int,
        minor: int,
        revision: int,
        entity_size: int,
        entity_list: list[HAEntity],
    ) -> None:
        self.__device_type = device_type
        self.__ip = ip
        self.__port = port
        self.__major = major
        self.__minor = minor
        self.__revision = revision
        self.__entity_size = entity_size
        self.__entity_list = entity_list

    def convert_to_bytes(self) -> bytes:
        """转换成字节数组."""
        buf = bytearray()
        strArray = self.__ip.split(".")
        buf.extend(
            struct.pack(
                "!BBBBBHBBBB",
                self.__device_type,
                int(strArray[0]),
                int(strArray[1]),
                int(strArray[2]),
                int(strArray[3]),
                self.__port,
                self.__major,
                self.__minor,
                self.__revision,
                self.__entity_size,
            )
        )

        if self.__entity_list is not None:
            for entity in self.__entity_list:
                buf.extend(entity.convert_to_bytes())
        return buf


class MulticastReplyMessage:
    """组播回复信息."""

    def __init__(self) -> None:
        pass

    @staticmethod
    def convert_to_bytes(seq: int, integration_info_data: bytes) -> bytes:
        """."""
        return PCMessage(
            0xAABB, 1, 0, 1, len(integration_info_data), seq, integration_info_data
        ).convert_to_bytes()


# +++++++++++++++++++++++Multicast消息定义 END ++++++++++++++++++++++++++++++++++++++++++++++
