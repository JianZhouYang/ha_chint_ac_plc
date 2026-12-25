"""灯光类."""

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ColorMode,
    LightEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, HTBUS_DEVICES_KEY, HTBUS_NOTYFIY_MANAGE_KEY
from .ht_device import HTBusDevice, LightDevice, LightGroupDevice
from .notify import NotifyManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Light实体类添加."""

    light_devices = []
    htbus_devices: list[HTBusDevice] = hass.data[DOMAIN][HTBUS_DEVICES_KEY][
        entry.entry_id
    ]
    for htbus_device_info in htbus_devices:
        if isinstance(htbus_device_info, LightGroupDevice):
            light = HTBusLightGroupEntity(entry.entry_id, htbus_device_info)
            light_devices.append(light)
        elif isinstance(htbus_device_info, LightDevice):
            light = HTBusLightEntity(entry.entry_id, htbus_device_info)
            light_devices.append(light)

    if len(light_devices) > 0:
        async_add_entities(light_devices)


class HTBusLightEntity(LightEntity):
    """Light实体类."""

    def __init__(self, config_entry_id: str, device: LightDevice) -> None:
        self.__config_entry_id = config_entry_id
        self.__device = device
        self._attr_unique_id = device.uuid
        self._attr_name = f"[{device.addr}]_{device.modeName}"
        self._attr_should_poll = False
        self._attr_supported_color_modes = {ColorMode.COLOR_TEMP}
        self._attr_color_mode = ColorMode.COLOR_TEMP
        self._attr_max_color_temp_kelvin = 6500
        self._attr_min_color_temp_kelvin = 2700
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
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        """Return True if the automation is enabled."""
        return self._is_on

    async def async_added_to_hass(self) -> None:
        """实体添加."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.add_dimming_callback(
            self.__config_entry_id, self.__device.addr, self.on_dimmer_changed
        )

    async def async_will_remove_from_hass(self) -> None:
        """实体删除."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.remove_dimming_callback(
            self.__config_entry_id, self.__device.addr
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the entity on."""
        # print(f"async_turn_on--->{kwargs}")
        brightness = self._attr_brightness
        color_temp_kelvin = self._attr_color_temp_kelvin
        if len(kwargs) == 0:
            brightness = 255
            color_temp_kelvin = 2700
            self._attr_brightness = brightness
            # self._attr_color_temp = 182
            self._attr_color_temp_kelvin = color_temp_kelvin
        else:
            if ATTR_BRIGHTNESS in kwargs:
                brightness = kwargs[ATTR_BRIGHTNESS]
                self._attr_brightness = brightness
            # if ATTR_COLOR_TEMP in kwargs:
            #     self._attr_color_temp = kwargs[ATTR_COLOR_TEMP]
            if ATTR_COLOR_TEMP_KELVIN in kwargs:
                color_temp_kelvin = kwargs[ATTR_COLOR_TEMP_KELVIN]
                self._attr_color_temp_kelvin = color_temp_kelvin
                if brightness is None or brightness == 0:
                    brightness = 255
                    self._attr_brightness = brightness

        self.__device.turn_on(brightness, color_temp_kelvin)
        self._is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the entity off."""
        # print(f"async_turn_off--->{kwargs}")
        self.__device.turn_off()
        self._is_on = False
        self.async_write_ha_state()

    def on_dimmer_changed(self, brightness: int, temperature: int, speed: int):
        """."""
        # print(
        #     f"on_dimmer_changed--->brightness:{brightness}  temperature:{temperature} speed:{speed}"
        # )
        self.__device.on_changed(brightness, temperature)
        if brightness == 0:
            self._is_on = False
        else:
            self._is_on = True
            self._attr_brightness = brightness
            self._attr_color_temp_kelvin = temperature

        self.async_write_ha_state()
        # self.async_schedule_update_ha_state()


class HTBusLightGroupEntity(LightEntity):
    """Light实体类."""

    def __init__(self, config_entry_id: str, device: LightGroupDevice) -> None:
        self.__config_entry_id = config_entry_id
        self.__device = device
        self._attr_unique_id = device.uuid
        self._attr_name = f"[{device.addr}]_{device.modeName}"
        self._attr_should_poll = False
        self._attr_supported_color_modes = {ColorMode.COLOR_TEMP}
        self._attr_color_mode = ColorMode.COLOR_TEMP
        self._attr_max_color_temp_kelvin = 6500
        self._attr_min_color_temp_kelvin = 2700
        self._is_on = False

    @property
    def device_info(self) -> DeviceInfo:
        """返回信息."""
        return {
            "identifiers": {
                (DOMAIN, self.__device.uuid)
            },  # 必须与注册设备时的设备信息中的identifiers一致，才能与对应设备绑定
            "name": f"[{self.__device.addr}]_{self.__device.modeName}_{self.__device.uuid}",
            "model": self.__device.modeName,
            "manufacturer": self.__device.manufacturer,
            "serial_number": self.__device.uuid,
            "sw_version": self.__device.version,
        }

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        """Return True if the automation is enabled."""
        return self._is_on

    async def async_added_to_hass(self) -> None:
        """实体添加."""
        notifyManage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notifyManage.add_group_dimming_callback(
            self.__config_entry_id, self.__device.addr, self.on_dimmer_changed
        )

    async def async_will_remove_from_hass(self) -> None:
        """实体删除."""
        notifyManage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notifyManage.remove_group_dimming_callback(
            self.__config_entry_id, self.__device.addr
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the entity on."""
        # print(f"async_turn_on--->{kwargs}")
        brightness = self._attr_brightness
        color_temp_kelvin = self._attr_color_temp_kelvin
        if len(kwargs) == 0:
            brightness = 255
            color_temp_kelvin = 2700
            self._attr_brightness = brightness
            # self._attr_color_temp = 182
            self._attr_color_temp_kelvin = color_temp_kelvin
        else:
            if ATTR_BRIGHTNESS in kwargs:
                brightness = kwargs[ATTR_BRIGHTNESS]
                self._attr_brightness = brightness
            # if ATTR_COLOR_TEMP in kwargs:
            #     self._attr_color_temp = kwargs[ATTR_COLOR_TEMP]
            if ATTR_COLOR_TEMP_KELVIN in kwargs:
                color_temp_kelvin = kwargs[ATTR_COLOR_TEMP_KELVIN]
                self._attr_color_temp_kelvin = color_temp_kelvin
                if brightness is None or brightness == 0:
                    brightness = 255
                    self._attr_brightness = brightness

        self.__device.turn_on(brightness, color_temp_kelvin)
        self._is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the entity off."""
        # print(f"async_turn_off--->{kwargs}")
        self.__device.turn_off()
        self._is_on = False
        self.async_write_ha_state()

    def on_dimmer_changed(self, brightness: int, temperature: int, speed: int):
        """."""
        # print(
        #     f"on_dimmer_changed--->brightness:{brightness}  temperature:{temperature} speed:{speed}"
        # )
        self.__device.on_changed(brightness, temperature)
        if brightness == 0:
            self._is_on = False
        else:
            self._is_on = True
            self._attr_brightness = brightness
            self._attr_color_temp_kelvin = temperature

        self.async_write_ha_state()
        # self.async_schedule_update_ha_state()
