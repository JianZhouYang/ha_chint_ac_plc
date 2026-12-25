"""继电器类."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, HTBUS_DEVICES_KEY, HTBUS_NOTYFIY_MANAGE_KEY
from .ht_device import HTBusDevice, HTBusRelay
from .notify import NotifyManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """relay实体类添加."""

    relay_devices = []
    htbus_devices: list[HTBusDevice] = hass.data[DOMAIN][HTBUS_DEVICES_KEY][
        entry.entry_id
    ]
    for htbus_device_info in htbus_devices:
        if htbus_device_info.has_relay():
            count = htbus_device_info.get_channel_count()
            for num in range(count):
                relay = HTBusSwitchEntity(entry.entry_id, htbus_device_info, num)
                relay_devices.append(relay)

    if len(relay_devices) > 0:
        async_add_entities(relay_devices)


class HTBusSwitchEntity(SwitchEntity):
    """继电器实体类."""

    def __init__(
        self,
        config_entry_id: str,
        device: HTBusRelay,
        channel_num: int = 0,
    ) -> None:
        """."""
        self.__config_entry_id = config_entry_id
        self.__device = device
        self.__channel_num = channel_num
        self._attr_unique_id = f"{device.uuid}_{channel_num}"
        self._attr_name = f"[{device.addr}]_{device.modeName}_channel{channel_num + 1}"
        self._attr_should_poll = False
        self._is_on = False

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

    @property
    def is_on(self) -> bool:
        """Return True if the automation is enabled."""
        return self._is_on

    async def async_added_to_hass(self) -> None:
        """."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.add_relay_callback(
            self.__config_entry_id,
            self.__device.addr,
            self.__channel_num,
            self.on_relay_changed,
        )

    async def async_will_remove_from_hass(self) -> None:
        """."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.remove_relay_callback(
            self.__config_entry_id, self.__device.addr, self.__channel_num
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn MyFan on."""
        # print(f"HTBusSwitch async_turn_on---->{kwargs}")
        self.__device.set_channel_status(self.__channel_num, True)
        self._is_on = True
        # self.async_write_ha_state()
        self.async_schedule_update_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn MyFan off."""
        # print(f"HTBusSwitch async_turn_off---->{kwargs}")
        self.__device.set_channel_status(self.__channel_num, False)
        self._is_on = False
        # self.async_write_ha_state()
        self.async_schedule_update_ha_state()

    def on_relay_changed(self, index: int, state: bool):
        """."""
        self._is_on = state
        self.async_write_ha_state()
