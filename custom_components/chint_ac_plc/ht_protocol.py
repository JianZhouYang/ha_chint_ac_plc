"""."""

import struct


class HTProtocol:
    """协议类."""

    FUNC_READ_REGISTERS = 0x03
    FUNC_WRITE_SINGLE_REGISTER = 0x06
    FUNC_WRITE_MULTIPLE_REGISTERS = 0x10
    FUNC_WRITE_MULTIPLE_REGISTERS_GROUP = 0x20
    REG_DIMMER_BRIGHTNESS = 0x0020
    REG_RELAY_CHANNEL_START = 0x0030

    _bus_crc_table = [
        0x0000,
        0xCC01,
        0xD801,
        0x1400,
        0xF001,
        0x3C00,
        0x2800,
        0xE401,
        0xA001,
        0x6C00,
        0x7800,
        0xB401,
        0x5000,
        0x9C01,
        0x8801,
        0x4400,
    ]

    @staticmethod
    def _crc16(data) -> int:
        # CRC16算法的多项式为x16+x15+x2+1 (0x8005)
        crc = 0xFFFF
        ch = 0
        for byte in data:
            ch = byte
            crc = HTProtocol._bus_crc_table[(ch ^ crc) & 15] ^ (crc >> 4)
            crc = HTProtocol._bus_crc_table[((ch >> 4) ^ crc) & 15] ^ (crc >> 4)
        return crc

    @staticmethod
    def _clamp(value: int, minimum: int, maximum: int) -> int:
        return max(minimum, min(value, maximum))

    @staticmethod
    def _is_valid_address(address: int) -> bool:
        return 0 <= address <= 127 or address == 0xFF

    @staticmethod
    def _build_frame(
        subnet: int, addr: int, func: int, data: bytes | bytearray
    ) -> bytearray | None:
        if not HTProtocol._is_valid_address(subnet) or not HTProtocol._is_valid_address(
            addr
        ):
            return None
        if len(data) > 255:
            return None

        frame = bytearray([subnet, addr, func, len(data)])
        frame.extend(data)
        crc = HTProtocol._crc16(frame)
        frame.append(crc & 0xFF)
        frame.append((crc >> 8) & 0xFF)
        return frame

    def __init__(self) -> None:
        pass

    @staticmethod
    def get_read_registers_data(
        addr: int,
        start_register: int,
        count: int,
        subnet: int = 0,
    ) -> bytearray | None:
        """生成读寄存器数据（设备地址读多个寄存器）."""
        if not HTProtocol._is_valid_address(addr):
            return None
        if count <= 0 or count > 125:
            return None
        if start_register < 0 or start_register > 0xFFFF:
            return None

        data = struct.pack("!HH", start_register, count)
        return HTProtocol._build_frame(
            subnet, addr, HTProtocol.FUNC_READ_REGISTERS, data
        )

    @staticmethod
    def get_dimming_data(
        id: int,
        speed: int,
        brightness: int,
        colorTemperature: int,
        subnet: int = 0,
    ) -> bytearray | None:
        """生成调光数据（设备地址写多个寄存器 0x0020-0x0022）."""
        if not HTProtocol._is_valid_address(id):
            return None

        data = struct.pack(
            "!HHHHH",
            HTProtocol.REG_DIMMER_BRIGHTNESS,
            3,
            HTProtocol._clamp(brightness, 0, 254),
            HTProtocol._clamp(colorTemperature, 2700, 6500),
            HTProtocol._clamp(speed, 0, 0xFFFF),
        )
        return HTProtocol._build_frame(
            subnet, id, HTProtocol.FUNC_WRITE_MULTIPLE_REGISTERS, data
        )

    @staticmethod
    def get_group_dimming_data(
        id: int,
        speed: int,
        brightness: int,
        colorTemperature: int,
        subnet: int = 0,
    ) -> bytearray | None:
        """生成组调光数据（组地址写多个寄存器 0x0020-0x0022）."""
        if not HTProtocol._is_valid_address(id):
            return None

        data = struct.pack(
            "!HHHHH",
            HTProtocol.REG_DIMMER_BRIGHTNESS,
            3,
            HTProtocol._clamp(brightness, 0, 254),
            HTProtocol._clamp(colorTemperature, 2700, 6500),
            HTProtocol._clamp(speed, 0, 0xFFFF),
        )
        return HTProtocol._build_frame(
            subnet, id, HTProtocol.FUNC_WRITE_MULTIPLE_REGISTERS_GROUP, data
        )

    @staticmethod
    def get_relay_status_data(
        addr: int,
        index: int,
        state: bool,
        subnet: int = 0,
    ) -> bytearray | None:
        """生成继电器数据（设备地址写单个寄存器）."""
        if not HTProtocol._is_valid_address(addr):
            return None
        if index < 0 or index > 7:
            return None

        channel_status = 1 if state else 0
        data = struct.pack(
            "!HH", HTProtocol.REG_RELAY_CHANNEL_START + index, channel_status
        )
        return HTProtocol._build_frame(
            subnet, addr, HTProtocol.FUNC_WRITE_SINGLE_REGISTER, data
        )
