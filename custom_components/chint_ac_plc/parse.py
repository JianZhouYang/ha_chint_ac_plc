import logging
import struct
import threading

from .ht_protocol import HTProtocol
from .models import (
    CHINT_BUS_FUNC_READ,
    CHINT_BUS_FUNC_REPORT,
    PC_MESSAGE_FIXED_SIZE,
    ChintBusMessage,
    ChintRegisterValue,
    PCMessage,
)

_LOGGER = logging.getLogger(__name__)


class HTBusDataParser:
    """."""

    def __init__(self) -> None:
        """."""
        self.__data = bytearray()

    @staticmethod
    def _is_valid_address(address: int) -> bool:
        return 0 <= address <= 127 or address == 0xFF

    def parse_data_from_serial(self, data: bytes) -> list[ChintBusMessage]:
        """解析serial收到的数据."""
        messageList: list[ChintBusMessage] = []
        self.__data.extend(data)
        array = self.__data

        while True:
            dataSize = len(array)
            if dataSize < 4:
                break
            subnet = array[0]
            addr = array[1]
            func = array[2]
            if not self._is_valid_address(subnet) or not self._is_valid_address(addr):
                _LOGGER.info(
                    "Serial port frame header address is illegal, delete 1 byte"
                )
                array.pop(0)
                continue

            if func & 0x80:
                totalSize = 6
                if dataSize < totalSize:
                    break
                payloadEnd = 4
            else:
                payload = array[3]
                totalSize = 6 + payload
                if dataSize < totalSize:
                    break
                payloadEnd = 4 + payload

            expectedCrc = array[totalSize - 2] | (array[totalSize - 1] << 8)
            crc = HTProtocol._crc16(array[0:payloadEnd])
            if crc != expectedCrc:
                _LOGGER.info("Serial port frame CRC check failed, delete 1 byte")
                array.pop(0)
                continue

            if func & 0x80:
                msg = ChintBusMessage(
                    subnet,
                    addr,
                    func,
                    exception_code=array[3],
                )
            else:
                payloadData = bytes(array[4:payloadEnd])
                items: list[ChintRegisterValue] = []
                if (
                    func in (CHINT_BUS_FUNC_REPORT, CHINT_BUS_FUNC_READ)
                    and len(payloadData) % 4 == 0
                ):
                    items = [
                        ChintRegisterValue.parse(payloadData[i : i + 4])
                        for i in range(0, len(payloadData), 4)
                    ]
                msg = ChintBusMessage(subnet, addr, func, payloadData, items)

            messageList.append(msg)
            del array[0:totalSize]
        return messageList


class ParseHelp:
    """."""

    def __init__(self) -> None:
        """."""
        self.__data_from_pc = bytearray()
        self.__lock_from_pc_data = threading.Lock()
        self.__htbus_data_parser_map: dict[str, HTBusDataParser] = {}

    def parse_data_from_pc_client(self, data: bytes) -> list[PCMessage]:
        """."""
        with self.__lock_from_pc_data:
            messagegList = []
            self.__data_from_pc.extend(data)
            buf = self.__data_from_pc
            # print(f"buf---->{buf.hex()}")

            # AA BB 00 01 00 00 00 80 00 00 00 01
            while True:
                dataSize = len(buf)
                if dataSize < PC_MESSAGE_FIXED_SIZE:
                    # _LOGGER.info(f"Data size:{dataSize},Less than the data definition,stop parsing")
                    break
                head_a = buf[0]
                head_b = buf[1]
                if (
                    format(head_a, "02x").upper() == "AA"
                    and format(head_b, "02x").upper() == "BB"
                ):
                    packed_data = struct.unpack("!H", buf[6:8])
                    payload = packed_data[0]
                    # _LOGGER.info(f"payload---->{payload}")
                    total = PC_MESSAGE_FIXED_SIZE + payload
                    if dataSize < total:
                        # _LOGGER.info(
                        #     "Data size:%d,Less than the actual required length%d,the data has not been received completely and will be processed after it is received",
                        #     dataSize,
                        #     total,
                        # )
                        break

                    msg = PCMessage.parse(buf[0:total])
                    messagegList.append(msg)

                    del buf[0:total]
                else:
                    _LOGGER.info("The first byte is not AA, delete it")
                    buf.pop(0)

            return messagegList

    def parse_data_from_tcp_htbus(
        self, entry_id: str, data: bytes
    ) -> list[ChintBusMessage]:
        """."""
        return self.parse_data_from_serial_htbus(entry_id, data)

    def parse_data_from_serial_htbus(
        self, entry_id: str, data: bytes
    ) -> list[ChintBusMessage]:
        """."""
        parser = self.__htbus_data_parser_map.get(entry_id)
        if parser is None:
            parser = HTBusDataParser()
            self.__htbus_data_parser_map[entry_id] = parser
        return parser.parse_data_from_serial(data)
