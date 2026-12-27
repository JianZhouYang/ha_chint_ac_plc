"""数据对象类."""

import json
from typing import override

from .ht_protocol import HTProtocol


class ChintDeviceType:
    """设备类型定义."""

    DIMMING_DRIVER = 0x01
    SWITCH_PANEL = 0x02
    RELAY_MODULE = 0x03
    HUMAN_SENSOR = 0x04

    @staticmethod
    def get_type_name(type: int) -> str:
        """获取设备类型名称."""
        ty_name = "未知类型"
        match type:
            case 0x01:
                ty_name = "调光驱动"
            case 0x02:
                ty_name = "开关面板"
            case 0x03:
                ty_name = "继电器模块"
            case 0x04:
                ty_name = "人体感应传感器"
        return ty_name


chint_device_model_map: dict[int, str] = {
    0x0100: "群组调光驱动",
    0x0101: "5~12W恒流调光驱动电源",
    0x0102: "15~24W恒流调光驱动电源",
    0x0103: "25~36W恒流调光驱动电源",
    0x0104: "39~48W恒流调光驱动电源",
    0x0105: "50~60W恒流调光驱动电源",
    0x0108: "10A恒压调光模块",
    0x0109: "20A恒压调光模块",
    0x010A: "100W恒压调光驱动电源",
    0x010B: "200W恒压调光驱动电源",
    0x010C: "300W恒压调光驱动电源",
    0x010D: "400W恒压调光驱动电源",
    0x010E: "150W工矿灯",
    0x010F: "200W工矿灯",
    0x0201: "8键场景面板",
    0x0202: "8键2路继电器面板",
    0x0203: "4键场景面板",
    0x0204: "4键2路继电器面板",
    0x0205: "6键场景面板",
    0x0206: "6键2路继电器面板",
    0x0301: "2路继电器开关模块",
    0x0302: "1路继电器开关模块",
    0x0303: "1路继电器（含人感/光照）模块",
    0x0401: "红外微波双鉴人体感应传感器",
    0x0402: "微波人感（含光照）传感器",
}


class HTBusDevice:
    """设备基类."""

    def __init__(
        self,
        uuid: str,
        addr: int,
        model: int,
        type: int,
        version: str,
        gidStr: str = "",
        protoVersion: int = 0,
        remark: str = "",
        manufacturer="CHINT",
        panel_key_count: int = 1,
        netid: int = 0,
    ) -> None:
        """."""
        self.__uuid = uuid
        self.__addr = addr
        self.__model = model
        self.__type = type
        self.__version = version
        self.__gidStr = gidStr
        self.__protoVersion = protoVersion
        self.__remark = remark
        self.__manufacturer = manufacturer
        self.__panel_key_count = panel_key_count
        self.__entity_id = ""
        self.__callback = None
        self._bus_id = netid

    @property
    def uuid(self) -> str:
        """."""
        return self.__uuid

    @property
    def addr(self) -> int:
        """."""
        return self.__addr

    @property
    def model(self) -> int:
        """."""
        return self.__model

    @property
    def type(self) -> int:
        """."""
        return self.__type

    @property
    def version(self) -> str:
        """."""
        return self.__version

    @property
    def gidStr(self) -> str:
        """."""
        return self.__gidStr

    @property
    def protoVersion(self) -> int:
        """."""
        return self.__protoVersion

    @property
    def modeName(self) -> str:
        """."""
        return chint_device_model_map.get(self.__model, "未知型号")

    @property
    def bus_id(self) -> int:
        """."""
        return self._bus_id

    @property
    def remark(self) -> str:
        """."""
        return self.__remark

    @remark.setter
    def remark(self, value):
        self._remark = value

    @property
    def manufacturer(self) -> str:
        """."""
        return self.__manufacturer

    @property
    def panel_key_count(self) -> int:
        """."""
        return self.__panel_key_count

    def release(self):
        """."""
        self.__callback = None

    def set_callback(self, bus_id: int, entity_id: str, callback):
        """设置发送数据callback."""
        if self._bus_id == 0:
            self._bus_id = bus_id
        self.__entity_id = entity_id
        self.__callback = callback

    def has_relay(self) -> bool:
        """是否有继电器."""
        return False

    def get_channel_count(self) -> int:
        """获取继电器通道数量."""
        return 0

    def _protected_send_data(self, buf: bytearray):
        # print(f"buf--->{buf.hex()}")
        if self.__callback is not None:
            self.__callback(self.__entity_id, buf)


class LightDevice(HTBusDevice):
    """灯."""

    # 时间间隔,30代表3秒
    __interval: int = 30
    __brightness: int = 255
    __temperature: int = 0

    def __dimming(self, id: int, speed: int, brightness: int, colorTemperature: int):
        # print(
        #     f"set light ID {id}  brightness--->{brightness}  colorTemperature--->{colorTemperature}"
        # )
        cmd_byte_array = HTProtocol.get_dimming_data(
            id, speed, brightness, colorTemperature, self._bus_id
        )
        if cmd_byte_array is None:
            return False
        super()._protected_send_data(cmd_byte_array)
        return True

    def turn_on(
        self,
        brightness: int | None,
        color_temp_kelvin: int | None,
    ):
        """调节灯光亮度及色温 brightness:0-255; color_temp_kelvin:6535-2000;."""
        if brightness is not None:
            self.__brightness = brightness
        if color_temp_kelvin is not None:
            self.__temperature = color_temp_kelvin

        return self.__dimming(
            self.addr, self.__interval, self.__brightness, self.__temperature
        )

    def turn_off(self):
        """关闭灯."""
        self.__brightness = 0
        return self.__dimming(
            self.addr, self.__interval, self.__brightness, self.__temperature
        )

    def on_changed(self, brightness: int, temperature: int):
        """同步亮度及色温."""
        self.__brightness = brightness
        self.__temperature = temperature

    def switch_255_to_6500(self, value: int):
        """."""
        return int(0.5 + 2700 + 3800 / 255.0 * value)


class LightGroupDevice(HTBusDevice):
    """灯组."""

    # 时间间隔,30代表3秒
    __interval: int = 30
    __brightness: int = 255
    __temperature: int = 0

    def __dimming(self, id: int, speed: int, brightness: int, colorTemperature: int):
        # print(
        #     f"set light group ID {id}  brightness--->{brightness}  colorTemperature--->{colorTemperature}"
        # )
        cmd_byte_array = HTProtocol.get_group_dimming_data(
            id, speed, brightness, colorTemperature, self._bus_id
        )
        if cmd_byte_array is None:
            return False
        super()._protected_send_data(cmd_byte_array)
        return True

    def turn_on(
        self,
        brightness: int | None,
        color_temp_kelvin: int | None,
    ):
        """调节灯光亮度及色温 brightness:0-255; color_temp_kelvin:6500-2700;."""
        if brightness is not None:
            self.__brightness = brightness
        if color_temp_kelvin is not None:
            self.__temperature = color_temp_kelvin

        return self.__dimming(
            self.addr, self.__interval, self.__brightness, self.__temperature
        )

    def turn_off(self):
        """关闭灯."""
        self.__brightness = 0
        return self.__dimming(
            self.addr, self.__interval, self.__brightness, self.__temperature
        )

    def on_changed(self, brightness: int, temperature: int):
        """同步亮度及色温."""
        self.__brightness = brightness
        self.__temperature = temperature

    def switch_255_to_6500(self, value: int):
        """."""
        return int(0.5 + 2700 + 3800 / 255.0 * value)


class HTBusRelay(HTBusDevice):
    """继电器."""

    def __set_status(self, addr: int, index: int, state: bool):
        # print(f"set relay ID {addr} channel {index} state {state}")

        cmd_byte_array = HTProtocol.get_relay_status_data(
            addr, index, state, self._bus_id
        )
        if cmd_byte_array is None:
            return
        super()._protected_send_data(cmd_byte_array)

    @override
    def has_relay(self) -> bool:
        """是否有继电器."""
        return True

    @override
    def get_channel_count(self) -> int:
        """获取继电器通道数."""
        if self.model == 0x0301:
            return 2
        if self.model in {0x0302, 0x0303}:
            return 1
        return 8

    def set_channel_status(self, index: int, state: bool):
        """设置继电器通道状态."""
        self.__set_status(self.addr, index, state)


class HTBusHWSceneTrigger(HTBusDevice):
    """华为场景触发器."""


class HTBusPanel(HTBusRelay):
    """面板."""

    def get_key_count(self) -> int:
        """获取面板按键数量."""

        if self.model in {0x0201, 0x0202}:
            return 8
        if self.model in {0x0203, 0x0204}:
            return 4
        if self.model in {0x0205, 0x0206}:
            return 6
        return self.panel_key_count

    @override
    def has_relay(self) -> bool:
        """是否有继电器."""
        if self.model in {0x0202, 0x0204, 0x0206}:
            return True
        return False

    @override
    def get_channel_count(self) -> int:
        """获取继电器通道数量."""
        if self.model in {0x0202, 0x0204, 0x0206}:
            return 2
        return 0


class ChintSensor(HTBusDevice):
    """正泰传感器."""

    def is_illuminance(self) -> bool:
        """是否有光照度."""
        if self.model in {0x0401, 0x0402}:
            return True
        return False

    def is_microwave(self) -> bool:
        """是否有微波."""
        if self.model == 0x0402:
            return True
        return False

    def is_Infrared(self) -> bool:
        """是否有红外."""
        if self.model == 0x0401:
            return True
        return False


def jsonstr_to_htbus_devices(jsonStr: str) -> list[HTBusDevice]:
    """json字串转成设备集合."""
    deviceList = []
    try:
        json_list = json.loads(jsonStr)
        devices = json_list if isinstance(json_list, list) else [json_list]
        for obj in devices:
            model = obj.get("model", 0)
            device_type = model >> 8
            version = obj.get("ver", "")
            netid = obj.get("netid", 0)
            match device_type:
                case ChintDeviceType.DIMMING_DRIVER:
                    device_cls = LightGroupDevice if model == 0x0100 else LightDevice
                    device = device_cls(
                        obj["uuid"],
                        obj["addr"],
                        model,
                        device_type,
                        version,
                        netid=netid,
                    )
                case ChintDeviceType.SWITCH_PANEL:
                    device = HTBusPanel(
                        obj["uuid"],
                        obj["addr"],
                        model,
                        device_type,
                        version,
                        netid=netid,
                    )
                case ChintDeviceType.RELAY_MODULE:
                    device = HTBusRelay(
                        obj["uuid"],
                        obj["addr"],
                        model,
                        device_type,
                        version,
                        netid=netid,
                    )
                case ChintDeviceType.HUMAN_SENSOR:
                    device = ChintSensor(
                        obj["uuid"],
                        obj["addr"],
                        model,
                        device_type,
                        version,
                        netid=netid,
                    )
                case _:
                    device = HTBusDevice(
                        obj["uuid"],
                        obj["addr"],
                        model,
                        device_type,
                        version,
                        netid=netid,
                    )

            deviceList.append(device)
    except Exception as e:
        print(str(e))

    return deviceList


def htbus_devices_to_jsonstr(devices: list[HTBusDevice]) -> str:
    """将设备转成json字串."""
    data_lists = []
    for device in devices:
        data = {
            "uuid": device.uuid,
            "addr": device.addr,
            "model": device.model,
            "ver": device.version,
            "netid": device.bus_id,
        }
        data_lists.append(data)

    json_str = ""
    try:
        json_str = json.dumps(data_lists)
    except Exception as e:
        print(str(e))

    # print(f"json_str--->{json_str}")
    return json_str
