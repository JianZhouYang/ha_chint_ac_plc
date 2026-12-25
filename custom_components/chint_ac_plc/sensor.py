"""Platform for sensor integration."""

from __future__ import annotations

from typing import override

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, HTBUS_DEVICES_KEY, HTBUS_NOTYFIY_MANAGE_KEY
from .ht_device import ChintSensor, HTBusDevice
from .notify import NotifyManager

# 红外人感
SENSOR_TYPE_INFRARED = 0x0060
# 微波人感
SENSOR_TYPE_MICROWAVE = 0x0061
# 红外或微波
SENSOR_TYPE_INFRARED_OR_MICROWAVE = 0x0062
# 微波与微波
SENSOR_TYPE_INFRARED_AND_MICROWAVE = 0x0063
# 光照度
SENSOR_TYPE_ILLUMINANCE = 0x0064
# 按键 1（单火线开关）
SENSOR_TYPE_SINGLE_WIRE_SWITCH_KEY_1 = 0x0065
# 按键 2（单火线开关）
SENSOR_TYPE_SINGLE_WIRE_SWITCH_KEY_2 = 0x0066

# 状态码映射
CHINT_SENSOR_STATE_MAP = {
    0: "无人",
    1: "来人",
    2: "离开",
    3: "有人",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """实体类添加."""

    sensor_devices = []
    htbus_devices: list[HTBusDevice] = hass.data[DOMAIN][HTBUS_DEVICES_KEY][
        entry.entry_id
    ]
    for htbus_device_info in htbus_devices:
        if isinstance(htbus_device_info, ChintSensor):
            if htbus_device_info.is_Infrared():
                sensor_dev = ChintInfraredSensorEntiry(
                    entry.entry_id,
                    htbus_device_info,
                )
                sensor_devices.append(sensor_dev)

            if htbus_device_info.is_microwave():
                sensor_dev = ChintMicrowaveSensorEntiry(
                    entry.entry_id,
                    htbus_device_info,
                )
                sensor_devices.append(sensor_dev)

            if htbus_device_info.is_illuminance():
                sensor_dev = ChintIlluminanceSensorEntiry(
                    entry.entry_id,
                    htbus_device_info,
                )
                sensor_devices.append(sensor_dev)

    if len(sensor_devices) > 0:
        async_add_entities(sensor_devices)


class ChintMicrowaveSensorEntiry(SensorEntity):
    """正泰微波传感器实体."""

    def __init__(
        self,
        config_entry_id: str,
        device: ChintSensor,
    ) -> None:
        # 初始化自定义属性
        self.__state_code = 0
        self.__sensor_type = SENSOR_TYPE_MICROWAVE & 0x0F
        self.__config_entry_id = config_entry_id
        self.__device = device
        self._attr_unique_id = f"{device.uuid}_{self.__sensor_type}"
        self._attr_name = f"[{device.addr}]_[微波]_{device.modeName}"
        self._attr_should_poll = False

    @property
    def device_info(self) -> DeviceInfo:
        """返回信息."""
        return {
            "identifiers": {
                (DOMAIN, self.__device.uuid)
            },  # 必须与注册设备时的设备信息中的identifiers一致,才能与对应设备绑定
            "name": f"[{self.__device.addr}]_{self.__device.modeName}_{self.__device.uuid}",
            "model": self.__device.modeName,
            "manufacturer": self.__device.manufacturer,
            "serial_number": self.__device.uuid,
            "sw_version": self.__device.version,
        }

    async def async_added_to_hass(self) -> None:
        """."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.add_sensor_callback(
            self.__config_entry_id,
            self.__device.addr,
            self.__sensor_type,
            self.update_state,
        )

    async def async_will_remove_from_hass(self) -> None:
        """."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.remove_sensor_callback(
            self.__config_entry_id, self.__device.addr, self.__sensor_type
        )

    @property
    @override
    def native_value(self) -> str | None:
        """Return the native value."""
        return CHINT_SENSOR_STATE_MAP.get(self.__state_code, "未知")

    def update_state(self, sensor_type: int, value: int):
        """."""
        if sensor_type == self.__sensor_type:
            self.__state_code = value
            self.async_write_ha_state()


class ChintInfraredSensorEntiry(SensorEntity):
    """正泰红外传感器实体."""

    def __init__(
        self,
        config_entry_id: str,
        device: ChintSensor,
    ) -> None:
        # 初始化自定义属性
        self.__state_code = 0
        self.__sensor_type = SENSOR_TYPE_INFRARED & 0x0F
        self.__config_entry_id = config_entry_id
        self.__device = device
        self._attr_unique_id = f"{device.uuid}_{self.__sensor_type}"
        self._attr_name = f"[{device.addr}]_[红外]_{device.modeName}"
        self._attr_should_poll = False

    @property
    def device_info(self) -> DeviceInfo:
        """返回信息."""
        return {
            "identifiers": {
                (DOMAIN, self.__device.uuid)
            },  # 必须与注册设备时的设备信息中的identifiers一致,才能与对应设备绑定
            "name": f"[{self.__device.addr}]_{self.__device.modeName}_{self.__device.uuid}",
            "model": self.__device.modeName,
            "manufacturer": self.__device.manufacturer,
            "serial_number": self.__device.uuid,
            "sw_version": self.__device.version,
        }

    async def async_added_to_hass(self) -> None:
        """."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.add_sensor_callback(
            self.__config_entry_id,
            self.__device.addr,
            self.__sensor_type,
            self.update_state,
        )

    async def async_will_remove_from_hass(self) -> None:
        """."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.remove_sensor_callback(
            self.__config_entry_id, self.__device.addr, self.__sensor_type
        )

    @property
    @override
    def native_value(self) -> str | None:
        """Return the native value."""
        return CHINT_SENSOR_STATE_MAP.get(self.__state_code, "未知")

    def update_state(self, sensor_type: int, value: int):
        """."""
        if sensor_type == self.__sensor_type:
            self.__state_code = value
            self.async_write_ha_state()


class ChintIlluminanceSensorEntiry(SensorEntity):
    """正泰光照度传感器实体."""

    def __init__(
        self,
        config_entry_id: str,
        device: ChintSensor,
    ) -> None:
        # 初始化自定义属性
        self.__illuminance = 0
        self.__sensor_type = SENSOR_TYPE_ILLUMINANCE & 0x0F
        self.__config_entry_id = config_entry_id
        self.__device = device
        self._attr_unique_id = f"{device.uuid}_{self.__sensor_type}"
        self._attr_name = f"[{device.addr}]_[光照度]_{device.modeName}"
        self._attr_should_poll = False
        self._attr_native_unit_of_measurement = "lx"

    @property
    def device_info(self) -> DeviceInfo:
        """返回信息."""
        return {
            "identifiers": {
                (DOMAIN, self.__device.uuid)
            },  # 必须与注册设备时的设备信息中的identifiers一致,才能与对应设备绑定
            "name": f"[{self.__device.addr}]_{self.__device.modeName}_{self.__device.uuid}",
            "model": self.__device.modeName,
            "manufacturer": self.__device.manufacturer,
            "serial_number": self.__device.uuid,
            "sw_version": self.__device.version,
        }

    async def async_added_to_hass(self) -> None:
        """."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.add_sensor_callback(
            self.__config_entry_id,
            self.__device.addr,
            self.__sensor_type,
            self.update_state,
        )

    async def async_will_remove_from_hass(self) -> None:
        """."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.remove_sensor_callback(
            self.__config_entry_id, self.__device.addr, self.__sensor_type
        )

    @property
    @override
    def native_value(self) -> int | None:
        """Return the native value."""
        return self.__illuminance

    def update_state(self, sensor_type: int, value: int):
        """."""
        if sensor_type == self.__sensor_type:
            self.__illuminance = value
            self.async_write_ha_state()
