"""The ht bus integration."""

from __future__ import annotations

import functools
import json
import logging
import os

from serialx import SerialException

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_call_later

from .bus_scheduler import PRIORITY_HIGH, BusSchedulerManager
from .const import (
    AC_PLC_TYPE,
    CONF_BAUD_RATE,
    CONF_BUS_ID,
    CONF_CHECK_DIGIT,
    CONF_CONNECTION_TYPE,
    CONF_DATA_BIT,
    CONF_POLL_ENABLED,
    CONF_POLL_INTERVAL,
    CONF_SERIAL_PORT,
    CONF_STOP_BIT,
    CONF_TCP_IP,
    CONF_TCP_PORT,
    CONN_TYPE_SERIAL,
    CONN_TYPE_TCP,
    DEVICE_DATA_SAVE_DIR,
    DEVICE_POLL_DEFAULT_INTERVAL,
    DEVICE_RESPONSE_TIMEOUT,
    DEVICE_STATE_POLL_ENABLED,
    DEVICE_WRITE_RETRY_COUNT,
    DOMAIN,
    HA_DEVICE_ENTRYS_KEY,
    HTBUS_DEVICES_KEY,
    HTBUS_MULTICAST_HOST,
    HTBUS_MULTICAST_PORT,
    HTBUS_NOTYFIY_MANAGE_KEY,
    TCP_SERVER_P0ORT,
    get_local_ip,
)
from .ht_bus_manager import HTBusEntity, HTBusManager
from .ht_device import (
    ChintDeviceType,
    HTBusDevice,
    htbus_devices_to_jsonstr,
    jsonstr_to_htbus_devices,
)
from .ht_serial import HTSerial, HTSerialManager
from .models import *
from .net.tcp_client import TcpClient, TcpClientStatus
from .net.tcp_server import TcpServer
from .net.udp_net import MulticastReceiver
from .notify import NotifyManager
from .parse import ParseHelp
from .poll_manager import DevicePollManager

_LOGGER = logging.getLogger(__name__)
_LOGGER.setLevel(logging.INFO)

# TODO List the platforms that you want to support.
# For your initial PR, limit it to 1 platform.
PLATFORMS: list[Platform] = [
    Platform.BUTTON,
    Platform.LIGHT,
    Platform.SENSOR,
    Platform.SWITCH,
]


REFRESH_DEVICE_REGISTER_ACTION_EVENT = "refresh_deveice_register_action_event"
EVENT_CONFIG_ENTRY_ID_KEY = "event_config_entry_id_key"

DEVICE_DATA_SAVE_FILE = f"{DEVICE_DATA_SAVE_DIR}/device.json"


def __save_device_data_from_pc_client(jsonStr: str, htbusEntity: HTBusEntity) -> int:
    """保存从pc端推送过来的."""
    try:
        newDeviceList = jsonstr_to_htbus_devices(jsonStr)
        htbus_devices_map: dict = htBusManager.hass.data[DOMAIN][HTBUS_DEVICES_KEY]
        # 要跟其它条目里的数据进行对比,如果有重复的uuid设备,不能保存
        for key, array in htbus_devices_map.items():
            if key == htbusEntity.entry_id:
                continue
            for newDev in newDeviceList:
                for oldDev in array:
                    if newDev.uuid == oldDev.uuid:
                        return 2

        htbus_devices: list[HTBusDevice] = htbus_devices_map.get(htbusEntity.entry_id)
        if htbus_devices is None:
            htbus_devices = []
        # 检查旧数据里已经有设备了
        for newDevice in newDeviceList:
            isExist = False
            for oldDevice in htbus_devices:
                if newDevice.uuid == oldDevice.uuid:
                    isExist = True
                    break
            if not isExist:
                htbus_devices.append(newDevice)

        deviceJsonStr = htbus_devices_to_jsonstr(htbus_devices)

        with open(htbusEntity.file, "w", encoding="utf-8") as file:
            file.write(deviceJsonStr)
            file.flush()
    except Exception as e:
        _LOGGER.error("Save Devices Fail. Error:%s", str(e))
        return 0
    return 1


def __get_devices_json_from_pc_client(htbusEntity: HTBusEntity) -> str:
    """获取条目设备列表的JSON字串."""
    deviceJsonStr = read_device_data_from_file(htbusEntity.file)
    return deviceJsonStr if deviceJsonStr else "[]"


def __delete_devices_from_pc_client(jsonStr: str, htbusEntity: HTBusEntity) -> int:
    """根据UUID删除条目设备."""
    try:
        uuids = json.loads(jsonStr)
        if not isinstance(uuids, list) or not all(
            isinstance(uuid, str) for uuid in uuids
        ):
            return 0

        deviceJsonStr = read_device_data_from_file(htbusEntity.file)
        devices = jsonstr_to_htbus_devices(deviceJsonStr) if deviceJsonStr else []
        uuid_set = set(uuids)
        remaining = [device for device in devices if device.uuid not in uuid_set]

        with open(htbusEntity.file, "w", encoding="utf-8") as file:
            file.write(htbus_devices_to_jsonstr(remaining))
            file.flush()
    except Exception as e:
        _LOGGER.error("Delete Devices Fail. Error:%s", str(e))
        return 0
    return 1


def receive_data_from_pc_tcp_client_thread(clientId: str, data: bytes):
    """接收PC客户端数据Callback,运行在子线程中."""
    _LOGGER.info("收到来自%s的数据：%d", clientId, len(data))

    msgList = parseHelp.parse_data_from_pc_client(data)
    if len(msgList) <= 0:
        return
    for msg in msgList:
        cmd = msg.cmd
        # _LOGGER.info("Msg cmd--->%d", cmd)
        if cmd == PC_MESSAGE_TYPE_ADD_DEVICE:
            # 保存pc端推送的设备
            add_msg = PCAddDevicesMessage.parse(msg.data)
            htbus_entity = htBusManager.get_htbus_entity(add_msg.config_entry_id)
            # _LOGGER.info("jsonStr--->%s", add_msg.jsonStr)
            result = 0
            if htbus_entity is not None:
                result = __save_device_data_from_pc_client(
                    add_msg.jsonStr, htbus_entity
                )
                _LOGGER.info(
                    "Save device data result--->%s",
                    "success" if result == 1 else "fail",
                )
                if result == 1:
                    # 刷新设备 发送事件
                    htBusManager.hass.bus.fire(
                        REFRESH_DEVICE_REGISTER_ACTION_EVENT,
                        {EVENT_CONFIG_ENTRY_ID_KEY: htbus_entity.entry_id},
                    )

            buf = create_def_pc_reply_message_data(
                PC_MESSAGE_TYPE_ADD_DEVICE,
                msg.seq,
                result,
            )
            tcpServer.send(clientId, buf)
        elif cmd == PC_MESSAGE_TYPE_CLEAR_DEVICE:
            clear_config_entry_id = msg.data.decode("utf-8")
            htbus_entity = htBusManager.get_htbus_entity(clear_config_entry_id)
            result = 0
            if htbus_entity is not None:
                saveFlie = htbus_entity.file
                if os.path.exists(saveFlie):
                    os.remove(saveFlie)
                    # 刷新设备 发送事件
                    htBusManager.hass.bus.fire(
                        REFRESH_DEVICE_REGISTER_ACTION_EVENT,
                        {EVENT_CONFIG_ENTRY_ID_KEY: clear_config_entry_id},
                    )
                result = 1

            buf = create_def_pc_reply_message_data(
                PC_MESSAGE_TYPE_CLEAR_DEVICE,
                msg.seq,
                result,
            )
            tcpServer.send(clientId, buf)
        elif cmd == PC_MESSAGE_TYPE_GET_GATE_INFO:
            try:
                entity_list: list[HAEntity] = []
                entries = htBusManager.hass.config_entries.async_entries(DOMAIN)
                for entity in entries:
                    connect_type = entity.data[CONF_CONNECTION_TYPE]
                    if connect_type == CONN_TYPE_TCP:
                        ip: str = entity.data[CONF_TCP_IP]
                        port: int = entity.data[CONF_TCP_PORT]
                    else:
                        ip: str = "0.0.0.0"
                        port: int = 0

                    bus_id: int = entity.data[CONF_BUS_ID]

                    ha_entity = HAEntity(
                        entity.entry_id,
                        ip,
                        port,
                        bus_id,
                        entity.data["sname"],
                    )
                    entity_list.append(ha_entity)

                local_ip = get_local_ip()
                info = HTBusIntegrationInfo(
                    AC_PLC_TYPE,
                    local_ip,
                    TCP_SERVER_P0ORT,
                    1,
                    0,
                    0,
                    len(entity_list),
                    entity_list,
                )
                info_buf = info.convert_to_bytes()
                buf = create_pc_reply_message_data(
                    PC_MESSAGE_TYPE_GET_GATE_INFO,
                    msg.seq,
                    info_buf,
                )
                tcpServer.send(clientId, buf)
                _LOGGER.info("已向 %s 发送回复", clientId)
            except Exception as e:
                _LOGGER.warning("Tcp Send Get Gate Info Error:%s", f"{e}")
        elif cmd == PC_MESSAGE_TYPE_GET_DEVICES:
            get_msg = PCGetDevicesMessage.parse(msg.data)
            htbus_entity = htBusManager.get_htbus_entity(get_msg.config_entry_id)
            devices_json = "[]"
            if htbus_entity is not None:
                try:
                    devices_json = __get_devices_json_from_pc_client(htbus_entity)
                except Exception as e:
                    _LOGGER.warning("Get Devices Fail. Error:%s", str(e))

            buf = create_pc_reply_message_data(
                PC_MESSAGE_TYPE_GET_DEVICES,
                msg.seq,
                devices_json.encode("utf-8"),
            )
            tcpServer.send(clientId, buf)
        elif cmd == PC_MESSAGE_TYPE_DELETE_DEVICES:
            delete_msg = PCDeleteDevicesMessage.parse(msg.data)
            htbus_entity = htBusManager.get_htbus_entity(delete_msg.config_entry_id)
            result = 0
            if htbus_entity is not None:
                result = __delete_devices_from_pc_client(
                    delete_msg.jsonStr, htbus_entity
                )
                if result == 1:
                    htBusManager.hass.bus.fire(
                        REFRESH_DEVICE_REGISTER_ACTION_EVENT,
                        {EVENT_CONFIG_ENTRY_ID_KEY: htbus_entity.entry_id},
                    )

            buf = create_def_pc_reply_message_data(
                PC_MESSAGE_TYPE_DELETE_DEVICES,
                msg.seq,
                result,
            )
            tcpServer.send(clientId, buf)
        else:
            _LOGGER.warning("Cmd %d is undefined", cmd)


def __process_read_response(config_entry_id: str, msg: ChintBusMessage):
    """处理读寄存器应答数据，调用已有通知方法更新UI."""
    values = {item.register: item.value for item in msg.items}
    if not values:
        return

    brightness = values.get(0x0020)
    if brightness is not None:
        if brightness >= 254:
            brightness = 255
        htBusNotifyManager.notify_dimming_changed(
            config_entry_id,
            msg.addr,
            brightness,
            values.get(0x0021, 2700),
            values.get(0x0022, 0),
        )

    for register in range(0x0030, 0x0038):
        if register in values:
            htBusNotifyManager.notify_relay_changed(
                config_entry_id, msg.addr, register - 0x0030, values[register]
            )

    for register in range(0x0040, 0x0042):
        if register in values:
            htBusNotifyManager.notify_relay_changed(
                config_entry_id, msg.addr, register - 0x0040, values[register]
            )

    sensor_register_map = {
        0x003A: 0x01,
        0x003B: 0x04,
    }
    for register, sensor_type in sensor_register_map.items():
        if register in values:
            htBusNotifyManager.notify_sensor_changed(
                config_entry_id, msg.addr, sensor_type, values[register]
            )

    for register in range(0x0060, 0x0067):
        if register in values:
            htBusNotifyManager.notify_sensor_changed(
                config_entry_id, msg.addr, register & 0x0F, values[register]
            )


def __process_data(config_entry_id: str, msg: ChintBusMessage):
    """."""
    # _LOGGER.info("subnet--->%d addr--->%d func--->%d", msg.subnet, msg.addr, msg.func)

    if msg.func != CHINT_BUS_FUNC_REPORT:
        busSchedulerManager.handle_message(config_entry_id, msg)
        if msg.func == CHINT_BUS_FUNC_READ and msg.exception_code is None:
            __process_read_response(config_entry_id, msg)
        return

    for item in msg.items:
        register = item.register
        value = item.value
        if 0x004D <= register <= 0x0054:
            key_index = register - 0x004D
            htBusNotifyManager.notify_panel_key_changed(
                config_entry_id, msg.addr, key_index, value
            )
        elif 0x0060 <= register <= 0x0066:
            tp = register & 0x0F
            htBusNotifyManager.notify_sensor_changed(
                config_entry_id, msg.addr, tp, value
            )


def async_received_data_from_htbus_tcp_server(
    config_entry_id: str, clientId: str, data: bytes
):
    """接收来自载波网关的数据,运行在事件循环中."""
    # _LOGGER.info("received from %s data:%d %s", clientId, len(data), data.hex())
    try:
        msg_list = parseHelp.parse_data_from_tcp_htbus(config_entry_id, data)
        for msg in msg_list:
            __process_data(config_entry_id, msg)
    except Exception as e:
        print(e)


def async_htbus_tcp_client_status_changed(
    config_entry_id: str, clientId: str, status: TcpClientStatus
):
    """HTBusTcpClient的连接状态发生变化的Callback."""
    status_str = "已连接" if status == TcpClientStatus.CONNECTED else "未连接"
    entry = htBusManager.hass.config_entries.async_get_entry(config_entry_id)
    if entry is None:
        return
    data = entry.data
    title = f"{data['sname']}[{data['ip']}:{data['port']}  {status_str}]"
    htBusManager.hass.config_entries.async_update_entry(
        entry,
        title=title,
    )


def __received_data_from_upd_multicast(ip: str, port: int, data: bytes):
    """接收到udp组播发来的数据."""
    # _LOGGER.info(
    #     "__received_data_from_upd_multicast--->%s  %s %s", ip, port, data.hex()
    # )
    if len(data) != 12 or data.hex().upper() != "AABB00010000000000000000":
        _LOGGER.warning(
            "The data length is insufficient or does not match the definition"
        )
        return

    unpacked_data = struct.unpack("!HHBBHI", data)
    if unpacked_data[2] != 0:
        return

    try:
        entity_list: list[HAEntity] = []
        entries = htBusManager.hass.config_entries.async_entries(DOMAIN)
        for entity in entries:
            connect_type = entity.data[CONF_CONNECTION_TYPE]
            if connect_type == CONN_TYPE_TCP:
                tcp_ip: str = entity.data[CONF_TCP_IP]
                tcp_port: int = entity.data[CONF_TCP_PORT]
            else:
                tcp_ip: str = "0.0.0.0"
                tcp_port: int = 0

            bus_id: int = entity.data[CONF_BUS_ID]

            ha_entity = HAEntity(
                entity.entry_id,
                tcp_ip,
                tcp_port,
                bus_id,
                entity.data["sname"],
            )
            entity_list.append(ha_entity)

        local_ip = get_local_ip()
        info = HTBusIntegrationInfo(
            AC_PLC_TYPE,
            local_ip,
            TCP_SERVER_P0ORT,
            1,
            0,
            0,
            len(entity_list),
            entity_list,
        )
        info_buf = info.convert_to_bytes()
        buf = MulticastReplyMessage.convert_to_bytes(unpacked_data[5], info_buf)
        multicast.send(ip, port, buf)
        _LOGGER.info("Reply has been sent to %s:%s", ip, port)
    except Exception as e:
        _LOGGER.warning("multicast send error:%s", f"{e}")


htBusNotifyManager = NotifyManager()
htBusManager = HTBusManager()
parseHelp = ParseHelp()
busSchedulerManager = BusSchedulerManager()
devicePollManager = DevicePollManager()
multicast: MulticastReceiver = None
# 与PC端相互
tcpServer: TcpServer = None


async def __async_send_to_entry(config_entry_id: str, data: bytes) -> bool:
    """通过条目对应的串口或TCP发送数据."""
    htbus_entity = htBusManager.get_htbus_entity(config_entry_id)
    if htbus_entity is None:
        _LOGGER.warning("Send data to htbus fail. Because HTBusEntity not found")
        return False

    try:
        if htbus_entity.connect_type == CONN_TYPE_TCP:
            tcp_client = htBusManager.get_htbus_tcp_client(config_entry_id)
            if tcp_client is None or not tcp_client.is_connect():
                _LOGGER.warning(
                    "Send data to HTBus fail. Because HTBusTcpClient not connected"
                )
                return False
            # _LOGGER.info("Tcp client start send data: %s", data.hex())
            await tcp_client.async_send(data, 0)
            return True

        serial_client = htBusManager.get_htbus_serial(config_entry_id)
        if serial_client is None or not serial_client.is_open:
            _LOGGER.warning("Send data to HTBus fail. Because HTSerial not opened")
            return False
        # _LOGGER.info("Serial client start send data: %s", data.hex())
        await serial_client.async_send(data, 0)
        return True
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Send data to HTBus fail: %s", err)
        return False


def send_data_to_htbus_callback(config_entry_id: str, buf: bytes):
    """将数据发向总线的callback（提交到条目调度队列）."""
    # _LOGGER.info("Send data to htbus, data seize:%d %s", len(buf), buf.hex())
    if len(buf) < 4:
        return

    scheduler = busSchedulerManager.get(config_entry_id)
    if scheduler is None:
        _LOGGER.warning("Send data to HTBus fail. Because scheduler not found")
        return

    subnet = buf[0]
    addr = buf[1]
    func = buf[2]

    scheduler.submit(
        frame=bytes(buf),
        subnet=subnet,
        addr=addr,
        func=func,
        priority=PRIORITY_HIGH,
        timeout=DEVICE_RESPONSE_TIMEOUT,
        retries=DEVICE_WRITE_RETRY_COUNT,
    )


def async_received_data_from_serial(config_entry_id: str, buf: bytes):
    """从串口接收到数据."""
    # _LOGGER.info("Received from serial data:%d %s", len(buf), buf.hex())
    try:
        msg_list = parseHelp.parse_data_from_serial_htbus(config_entry_id, buf)
        for msg in msg_list:
            __process_data(config_entry_id, msg)
    except Exception as e:
        print(e)


def main_stop():
    """集成删除时，关闭相关服务."""
    global multicast
    if multicast is not None:
        multicast.stop()
    multicast = None

    global tcpServer
    if tcpServer is not None:
        tcpServer.stop()
    tcpServer = None


def main_run():
    """集成开始运行时，初始化相关服务."""
    _LOGGER.info("Chint Bus Main Run")

    global multicast
    multicast = MulticastReceiver(
        HTBUS_MULTICAST_HOST,
        HTBUS_MULTICAST_PORT,
        __received_data_from_upd_multicast,
    )
    multicast.start()

    global tcpServer
    tcpServer = TcpServer(
        "0.0.0.0", TCP_SERVER_P0ORT, receive_data_from_pc_tcp_client_thread
    )
    tcpServer.startup()


def clean_device_cache_data_from_hass(hass: HomeAssistant, config_entry_id: str):
    """清理缓存在hass中的设备数据."""
    domain_dict: dict = hass.data.get(DOMAIN)
    if domain_dict is not None:
        # 清除HTBusDevice
        devices_map: dict = domain_dict.get(HTBUS_DEVICES_KEY)
        if devices_map is not None:
            device_list: list[HTBusDevice] = devices_map.pop(config_entry_id, None)
            if device_list is not None:
                for d in device_list:
                    d.release()
                device_list.clear()
        # 清除DeviceEntry
        ha_device_entrys_map: dict = domain_dict.get(HA_DEVICE_ENTRYS_KEY)
        if ha_device_entrys_map is not None:
            ha_device_entrys_map.clear()


def delete_all_device_and_entity(
    hass: HomeAssistant, device_registry: dr.DeviceRegistry, config_entry_id: str
):
    """清除所有已经注册了的设备及实体."""
    # 清除所有已经注册了的设备
    has_register_devices_list = dr.async_entries_for_config_entry(
        device_registry, config_entry_id
    )
    if len(has_register_devices_list) > 0:
        entity_reg = er.async_get(hass)
        # for device_entry in has_register_devices_list:
        #     # 获取此设备的所有实体
        #     entities = er.async_entries_for_device(
        #         entity_reg, device_entry.id, include_disabled_entities=True
        #     )
        #     if len(entities) > 0:
        #         # 删除所有关联实体
        #         print(f"entities size--->{len(entities)}")
        #         for entity_entry in entities:
        #             entity_reg.async_remove(entity_entry.entity_id)
        #     # 删除设备
        #     device_registry.async_remove_device(device_entry.id)
        entity_reg.async_clear_config_entry(config_entry_id)
        device_registry.async_clear_config_entry(config_entry_id)

    clean_device_cache_data_from_hass(hass, config_entry_id)


async def handle_refresh_deveice_register_action(event: Event):
    """处理接收到推送设备后的刷新事件."""
    refresh_config_entry_id = event.data.get(EVENT_CONFIG_ENTRY_ID_KEY)
    if refresh_config_entry_id is None or refresh_config_entry_id == "":
        return
    if htBusManager.hass is not None:
        htBusManager.hass.config_entries.async_schedule_reload(refresh_config_entry_id)


def read_device_data_from_file(devicesFilePath: str) -> str:
    """从文件中读取设备数据."""
    savaData = ""
    try:
        with open(devicesFilePath, encoding="utf-8") as file:
            savaData = file.read()
    except FileNotFoundError:
        _LOGGER.warning("Open File device.json Fail")
    return savaData


def htbus_tcp_client_create_or_reconnect(config_entry_id: str):
    """HTBusTcpClient创建或者重新连接."""
    htbus_entity = htBusManager.get_htbus_entity(config_entry_id)
    if htbus_entity is None:
        _LOGGER.warning(
            "HTBusTcpClient create or reconnect fail. Because HTBusEntity not found"
        )
        return
    tcp_client = htBusManager.get_htbus_tcp_client(config_entry_id)
    if tcp_client is None:
        tcp_client = TcpClient(
            async_received_data_from_htbus_tcp_server,
            config_entry_id,
            async_htbus_tcp_client_status_changed,
        )
        htBusManager.add_htbus_tcp_client(config_entry_id, tcp_client)
        tcp_client.async_connect(htbus_entity.ip, htbus_entity.port)
        return

    tcp_client.async_disConnect()

    async def wrapper(_):
        # _LOGGER.info("10秒到,开始重连TcpClient--->")
        tcp_client.async_connect(htbus_entity.ip, htbus_entity.port)

    async_call_later(htBusManager.hass, 10, wrapper)


def htbus_serial_status_update(config_entry_id: str, status_str: str):
    """更新串口打开状态."""
    entry = htBusManager.hass.config_entries.async_get_entry(config_entry_id)
    if entry is None:
        return
    data = entry.data
    title = f"{data['sname']}[{data[CONF_SERIAL_PORT]}  {status_str}]"
    htBusManager.hass.config_entries.async_update_entry(
        entry,
        title=title,
    )


async def htbus_serial_create_open(config_entry_id: str) -> None:
    """串口创建."""
    htbus_entity = htBusManager.get_htbus_entity(config_entry_id)
    if htbus_entity is None:
        _LOGGER.warning("Serial create fail. Because HTBusEntity not found")
        return
    serial_client = htBusManager.get_htbus_serial(config_entry_id)
    if serial_client is None:
        serial_client = HTSerial(config_entry_id, async_received_data_from_serial)
        htBusManager.add_htbus_serial(config_entry_id, serial_client)
    if serial_client.is_open:
        return

    try:
        await serial_client.async_open(
            htbus_entity.serial_port,
            baudrate=htbus_entity.baud_rate,
            bytesize=htbus_entity.data_bit,
            parity=HTSerialManager.convert_check_digit(htbus_entity.check_digit),
            stopbits=HTSerialManager.convert_stop_bits(htbus_entity.stop_bit),
        )
    except (OSError, SerialException) as err:
        _LOGGER.warning("Serial %s open fail: %s", htbus_entity.serial_port, err)
        htbus_serial_status_update(config_entry_id, "打开失败")
        return

    htbus_serial_status_update(config_entry_id, "已打开")


def _process_system_stop(hass: HomeAssistant, entry: ConfigEntry):
    async def _async_on_stop(event):
        # 这里执行重启/停止前的清理工作
        # 例如:关闭串口连接、保存状态、释放资源
        await devicePollManager.stop_all()
        await busSchedulerManager.close_all()
        _LOGGER.info("System stop, close tcp")
        htBusManager.close_all_htbus_tcp_client()

        _LOGGER.info("System stop, close serial")
        await htBusManager.close_all_htbus_serial(False)

    # 注册监听,返回的 cancel 函数可用于取消监听
    cancel_listener = hass.bus.async_listen_once(
        EVENT_HOMEASSISTANT_STOP, _async_on_stop
    )
    entry.async_on_unload(cancel_listener)  # 条目卸载时自动取消


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Set up ht bus from a config entry."""

    # print(f"entry.entry_id--->{entry.entry_id}")

    if not entry.update_listeners:
        entry.add_update_listener(async_update_options)

    # 获取设备管理对象
    device_registry = dr.async_get(hass)

    if not htBusManager.is_init:
        # _LOGGER.info("HTBusManager--->init")

        _process_system_stop(hass, entry)

        listener = hass.bus.async_listen(
            REFRESH_DEVICE_REGISTER_ACTION_EVENT, handle_refresh_deveice_register_action
        )

        htBusManager.ensureInitialized(hass, listener)

        hass.data[DOMAIN] = {
            HTBUS_NOTYFIY_MANAGE_KEY: htBusNotifyManager,
            HTBUS_DEVICES_KEY: {},
            HA_DEVICE_ENTRYS_KEY: {},
        }

        # 创建设备数据保存目录
        save_dir = hass.config.path(DEVICE_DATA_SAVE_DIR)
        await hass.async_add_executor_job(
            functools.partial(os.makedirs, save_dir, exist_ok=True)
        )
        main_run()
    else:
        # _LOGGER.info("HTBusManager--->has init")
        # 清除所有已经注册了的设备(集成第一次运行时不清除，要不已添加的自动化会失效)
        delete_all_device_and_entity(hass, device_registry, entry.entry_id)

    bus_id: int = entry.data["bus_id"]

    if not htBusManager.has_exist_htbus_entity(entry.entry_id):
        save_devices_flie = hass.config.path(
            f"{DEVICE_DATA_SAVE_DIR}/{entry.entry_id}.json"
        )
        connect_type = entry.data[CONF_CONNECTION_TYPE]
        if connect_type == CONN_TYPE_TCP:
            # 创建tcp连接
            ip: str = entry.data[CONF_TCP_IP]
            port: int = entry.data[CONF_TCP_PORT]
            client = HTBusEntity(entry.entry_id, ip, port, bus_id, save_devices_flie)
            htBusManager.add_htbus_entity(client)
            htbus_tcp_client_create_or_reconnect(entry.entry_id)
        else:
            # 创建串口连接
            serial_port: str = entry.data[CONF_SERIAL_PORT]
            check_digit: str = entry.data[CONF_CHECK_DIGIT]
            data_bit: int = entry.data[CONF_DATA_BIT]
            stop_bit: int = entry.data[CONF_STOP_BIT]
            baud_rate: int = entry.data[CONF_BAUD_RATE]
            client = HTBusEntity(
                entry.entry_id,
                "",
                0,
                bus_id,
                save_devices_flie,
                connect_type,
                serial_port,
                check_digit,
                data_bit,
                stop_bit,
                baud_rate,
            )
            htBusManager.add_htbus_entity(client)
            await htbus_serial_create_open(entry.entry_id)

    # 从设备文件中读取设备数据
    client = htBusManager.get_htbus_entity(entry.entry_id)
    if client is None:
        return

    if busSchedulerManager.get(entry.entry_id) is None:
        baud_rate = (
            client.baud_rate if client.connect_type == CONN_TYPE_SERIAL else None
        )

        async def send_func(data: bytes, entry_id: str = entry.entry_id) -> bool:
            return await __async_send_to_entry(entry_id, data)

        busSchedulerManager.create(entry.entry_id, send_func, baud_rate)

    deviceJsonStr = await hass.async_add_executor_job(
        read_device_data_from_file,
        client.file,
    )
    if deviceJsonStr == "":
        await devicePollManager.remove_entry(entry.entry_id)
        return
    devices = jsonstr_to_htbus_devices(deviceJsonStr)
    if len(devices) == 0:
        await devicePollManager.remove_entry(entry.entry_id)
        return

    # 为每个设备创建设备条目
    ha_devices: list[dr.DeviceEntry] = []
    for dev_info in devices:
        dev_info.set_callback(bus_id, entry.entry_id, send_data_to_htbus_callback)
        device = device_registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={
                (DOMAIN, dev_info.uuid)
            },  # 关键:唯一标识,实体通过identifiers与设备绑定
            name=f"[{dev_info.addr}]_{ChintDeviceType.get_type_name(dev_info.type)}_{dev_info.uuid}",
            model=dev_info.modeName,
            manufacturer=dev_info.manufacturer,
            serial_number=dev_info.uuid,
            sw_version=dev_info.version,
        )
        # 设备DeviceEntry对象更新方法
        # device = device_registry.async_update_device(
        #     device_id=device.id, name_by_user=dev_info.remark
        # )
        ha_devices.append(device)

    hass.data[DOMAIN][HTBUS_DEVICES_KEY][entry.entry_id] = devices
    hass.data[DOMAIN][HA_DEVICE_ENTRYS_KEY][entry.entry_id] = ha_devices

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    scheduler = busSchedulerManager.get(entry.entry_id)
    if scheduler is not None:
        poll_enabled = bool(
            entry.data.get(CONF_POLL_ENABLED, DEVICE_STATE_POLL_ENABLED)
        )
        poll_interval = float(
            entry.data.get(CONF_POLL_INTERVAL, DEVICE_POLL_DEFAULT_INTERVAL)
        )
        await devicePollManager.start_entry(
            entry.entry_id,
            scheduler,
            devices,
            poll_enabled,
            poll_interval,
        )

    return


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Unload a config entry."""
    # _LOGGER.info("Async_unload_entry------>")

    device_registry = dr.async_get(hass)
    has_register_devices_list = dr.async_entries_for_config_entry(
        device_registry, entry.entry_id
    )
    if len(has_register_devices_list) == 0:
        return

    await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> None:
    """集成条目删除."""
    # _LOGGER.info("Async_remove_entry------>")
    connect_type = config_entry.data[CONF_CONNECTION_TYPE]

    if config_entry.update_listeners:
        config_entry.update_listeners.clear()

    await devicePollManager.remove_entry(config_entry.entry_id)
    await busSchedulerManager.remove_entry(config_entry.entry_id)

    clean_device_cache_data_from_hass(hass, config_entry.entry_id)

    htBusManager.remove_htbus_entity(config_entry.entry_id)
    if connect_type == CONN_TYPE_TCP:
        htBusManager.remove_htbus_tcp_client(config_entry.entry_id)
    else:
        hass.async_create_task(
            htBusManager.async_remove_htbus_serial(config_entry.entry_id)
        )

    if htBusManager.htbus_entity_empty():
        htBusManager.release()
        main_stop()


async def async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Update options."""
    # 首次添加集成时,界面传入的数据保存在entry.data中;
    # 如果通过条目配置选项进行修改时,界面传入的数据保存在entry.options
    # 条目配置进行保存后,回调此方法,参数在entry.options中保存
    # 可以使用hass.config_entries.async_update_entry()更新条目的标题及data数据,这里在OptionsFlow中去更新
    connect_type = entry.data[CONF_CONNECTION_TYPE]
    if connect_type == CONN_TYPE_TCP:
        new_ip = entry.data[CONF_TCP_IP]
        new_port = entry.data[CONF_TCP_PORT]
        # _LOGGER.info("Async_update_options---->%s:%d", new_ip, new_port)
        if htBusManager.check_ip_port_changed(entry.entry_id, new_ip, new_port):
            # ip发生变化重新连接tcp
            _LOGGER.info("Tcp client create or reconnect--->")
            htbus_tcp_client_create_or_reconnect(entry.entry_id)
    elif htBusManager.check_serial_changed(
        entry.entry_id,
        entry.data[CONF_SERIAL_PORT],
        entry.data[CONF_CHECK_DIGIT],
        entry.data[CONF_DATA_BIT],
        entry.data[CONF_STOP_BIT],
        entry.data[CONF_BAUD_RATE],
    ):
        _LOGGER.info("Serial client changed, will reopen new--->")
        await htBusManager.async_remove_htbus_serial(entry.entry_id)
        await htbus_serial_create_open(entry.entry_id)

    poll_enabled = bool(entry.data.get(CONF_POLL_ENABLED, DEVICE_STATE_POLL_ENABLED))
    poll_interval = float(
        entry.data.get(CONF_POLL_INTERVAL, DEVICE_POLL_DEFAULT_INTERVAL)
    )
    await devicePollManager.reconfigure_entry(
        entry.entry_id, poll_enabled, poll_interval
    )
