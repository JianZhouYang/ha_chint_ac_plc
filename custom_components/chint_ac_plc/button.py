"""."""

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, HTBUS_DEVICES_KEY, HTBUS_NOTYFIY_MANAGE_KEY
from .ht_device import HTBusDevice, HTBusPanel
from .notify import NotifyManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """实体类添加."""

    panel_devices = []
    htbus_devices: list[HTBusDevice] = hass.data[DOMAIN][HTBUS_DEVICES_KEY][
        entry.entry_id
    ]
    for htbus_device_info in htbus_devices:
        if isinstance(htbus_device_info, HTBusPanel):
            count = htbus_device_info.get_key_count()
            for num in range(count):
                panel = HTBusPanelButton(entry.entry_id, htbus_device_info, num)
                panel_devices.append(panel)

    if len(panel_devices) > 0:
        async_add_entities(panel_devices)


class HTBusPanelButton(ButtonEntity):
    """."""

    def __init__(
        self,
        config_entry_id: str,
        device: HTBusPanel,
        key_index: int = 0,
    ) -> None:
        """."""
        self.__config_entry_id = config_entry_id
        self.__device = device
        self.__key_index = key_index
        self._attr_unique_id = f"{device.uuid}_{key_index}"
        self._attr_name = f"[{device.addr}]_{device.modeName}_key{key_index + 1}"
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
        notify_manage.add_panel_callback(
            self.__config_entry_id,
            self.__device.addr,
            self.__key_index,
            self.on_panel_key_click,
        )

    async def async_will_remove_from_hass(self) -> None:
        """."""
        notify_manage: NotifyManager = self.hass.data[DOMAIN][HTBUS_NOTYFIY_MANAGE_KEY]
        notify_manage.remove_panel_callback(
            self.__config_entry_id, self.__device.addr, self.__key_index
        )

    def on_panel_key_click(self, index: int, type: int):
        """面板的按键触发."""
        # print(f"面板的index--->{index}按键触发  type--->{type}")
        if index > self.__device.get_key_count():
            return

        # print("Pressing entity_id: %s", self.entity_id)
        self.hass.add_job(
            self.hass.services.async_call(
                "button",
                "press",
                {"entity_id": self.entity_id},
                blocking=False,
            )
        )

    async def async_press(self) -> None:
        """Press the button."""
        # print(f"面板的index--->{self.__key_index}按键按下")
