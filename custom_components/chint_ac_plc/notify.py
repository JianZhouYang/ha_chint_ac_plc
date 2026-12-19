"""通知类."""


class NotifyManager:
    """."""

    def __init__(self) -> None:
        """."""
        self.__dimmingMap: dict[str:dict] = {}
        self.__groupDimmingMap: dict[str:dict] = {}
        self.__relayMap: dict[str:dict] = {}
        self.__hwSceneTriggerMap: dict[str:dict] = {}
        self.__panelMap: dict[str:dict] = {}

    def add_group_dimming_callback(self, config_entry_id: str, addr: int, callback):
        """."""
        callbackMap = self.__groupDimmingMap.get(config_entry_id)
        if callbackMap is None:
            callbackMap = {}
            self.__groupDimmingMap[config_entry_id] = callbackMap

        if addr in callbackMap:
            return
        callbackMap[addr] = callback

    def remove_group_dimming_callback(self, config_entry_id: str, addr: int):
        """."""
        callbackMap = self.__groupDimmingMap.get(config_entry_id)
        if callbackMap is None:
            return
        if addr in callbackMap:
            del callbackMap[addr]

    def notify_group_dimming_changed(
        self,
        config_entry_id: str,
        addr: int,
        brightness: int,
        temperature: int,
        speed: int,
    ):
        """."""
        callbackMap = self.__groupDimmingMap.get(config_entry_id)
        if callbackMap is None:
            return
        if addr in callbackMap:
            callbackMap[addr](brightness, temperature, speed)

    def add_dimming_callback(self, config_entry_id: str, addr: int, callback):
        """."""
        callbackMap = self.__dimmingMap.get(config_entry_id)
        if callbackMap is None:
            callbackMap = {}
            self.__dimmingMap[config_entry_id] = callbackMap

        if addr in callbackMap:
            return
        callbackMap[addr] = callback

    def remove_dimming_callback(self, config_entry_id: str, addr: int):
        """."""
        callbackMap = self.__dimmingMap.get(config_entry_id)
        if callbackMap is None:
            return
        if addr in callbackMap:
            del callbackMap[addr]

    def notify_dimming_changed(
        self,
        config_entry_id: str,
        addr: int,
        brightness: int,
        temperature: int,
        speed: int,
    ):
        """."""
        callbackMap = self.__dimmingMap.get(config_entry_id)
        if callbackMap is None:
            return
        if addr in callbackMap:
            callbackMap[addr](brightness, temperature, speed)

    def add_relay_callback(self, config_entry_id: str, addr: int, index: int, callback):
        """."""
        callbackMap = self.__relayMap.get(config_entry_id)
        if callbackMap is None:
            callbackMap: dict = {}
            self.__relayMap[config_entry_id] = callbackMap
        k = addr * 1000 + index
        if k in callbackMap:
            return
        callbackMap[k] = callback

    def remove_relay_callback(self, config_entry_id: str, addr: int, index: int):
        """."""
        callbackMap = self.__relayMap.get(config_entry_id)
        if callbackMap is None:
            return
        k = addr * 1000 + index
        if k in callbackMap:
            del callbackMap[k]

    def notify_relay_changed(
        self, config_entry_id: str, addr: int, index: int, state: int
    ):
        """."""
        callbackMap = self.__relayMap.get(config_entry_id)
        if callbackMap is None:
            return
        k = addr * 1000 + index
        if k in callbackMap:
            callbackMap[k](index, state == 1)

    def add_sensor_callback(
        self, config_entry_id: str, addr: int, sensor_type: int, callback
    ):
        """."""
        callback_map = self.__hwSceneTriggerMap.get(config_entry_id)
        if callback_map is None:
            callback_map: dict = {}
            self.__hwSceneTriggerMap[config_entry_id] = callback_map

        k = addr * 1000 + sensor_type
        if k in callback_map:
            return
        callback_map[k] = callback

    def remove_sensor_callback(self, config_entry_id: str, addr: int, sensor_type: int):
        """."""
        callback_map = self.__hwSceneTriggerMap.get(config_entry_id)
        if callback_map is None:
            return
        k = addr * 1000 + sensor_type
        if k in callback_map:
            del callback_map[k]

    def notify_sensor_changed(
        self,
        config_entry_id: str,
        addr: int,
        sensor_type: int,
        value: int,
    ):
        """."""
        callback_map = self.__hwSceneTriggerMap.get(config_entry_id)
        if callback_map is None:
            return
        k = addr * 1000 + sensor_type
        if k in callback_map:
            callback_map[k](sensor_type, value)

    def add_panel_callback(
        self, config_entry_id: str, addr: int, key_index: int, callback
    ):
        """."""
        callbackMap = self.__panelMap.get(config_entry_id)
        if callbackMap is None:
            callbackMap: dict = {}
            self.__panelMap[config_entry_id] = callbackMap

        k = addr * 1000 + key_index
        if k in callbackMap:
            return
        callbackMap[k] = callback

    def remove_panel_callback(self, config_entry_id: str, addr: int, key_index: int):
        """."""
        callbackMap = self.__panelMap.get(config_entry_id)
        if callbackMap is None:
            return
        k = addr * 1000 + key_index
        if k in callbackMap:
            del callbackMap[k]

    def notify_panel_key_changed(
        self, config_entry_id: str, addr: int, index: int, type: int
    ):
        """."""
        callbackMap = self.__panelMap.get(config_entry_id)
        if callbackMap is None:
            return
        k = addr * 1000 + index
        if k in callbackMap:
            callbackMap[k](index, type)
