"""Constants for the ht bus integration."""

import socket

import netifaces

DOMAIN = "chint_ac_plc"

# 定义单选选项的值
CONN_TYPE_TCP = "tcp"
CONN_TYPE_SERIAL = "serial"

# 常量定义
CONF_BUS_ID = "bus_id"
CONF_CONNECTION_TYPE = "connection_type"
CONF_TCP_IP = "ip"
CONF_TCP_PORT = "port"
# 串口端口
CONF_SERIAL_PORT = "serial_port"
# 校验位
CONF_CHECK_DIGIT = "check_digit"
# 数据位
CONF_DATA_BIT = "data_bit"
# 停止位
CONF_STOP_BIT = "stop_bit"
# 波特率
CONF_BAUD_RATE = "baud_rate"
# 是否开启定时同步设备状态
CONF_POLL_ENABLED = "poll_enabled"
# 定时同步设备状态轮询间隔(秒)
CONF_POLL_INTERVAL = "poll_interval"

# 集成类型:直流
DC_PLC_TYPE = 1
# 集成类型:交流
AC_PLC_TYPE = 2

HTBUS_MULTICAST_HOST = "224.0.1.11"
HTBUS_MULTICAST_PORT = 9529

TCP_SERVER_P0ORT = 9900

HTBUS_NOTYFIY_MANAGE_KEY = "ht_bus_notify_manage_key"
HTBUS_DEVICES_KEY = "ht_bus_devices_key"
HA_DEVICE_ENTRYS_KEY = "ha_device_entrys_key"

SERVICE_UNIQUE_ID = "chint_bus_id"

STORAGE_PATH = ".storage/chint_ac_plc"

DEVICE_DATA_SAVE_DIR = f"{STORAGE_PATH}/device"

# 是否开启定时同步设备状态轮询
DEVICE_STATE_POLL_ENABLED = True
# 设备状态轮询最小周期(秒)
DEVICE_POLL_MIN_INTERVAL = 10.0
# 设备状态轮询默认周期(秒)
DEVICE_POLL_DEFAULT_INTERVAL = 20.0
# 设备状态轮询最大周期(秒)
DEVICE_POLL_MAX_INTERVAL = 120.0
# 轮询周期至少是本轮耗时的倍数(控制总线占用比例)
DEVICE_POLL_DURATION_FACTOR = 4.0
# 初始按设备请求数粗估每请求耗时(秒，按网关交互上限 200ms 估算)
DEVICE_POLL_ESTIMATED_REQUEST_TIME = 0.2
# 应答超时时间(秒，网关与设备交互限制在200ms以内，预留100ms余量)
DEVICE_RESPONSE_TIMEOUT = 0.3
# 写命令超时重试次数(0 表示只发送一次，失败不重试)
DEVICE_WRITE_RETRY_COUNT = 0
# 轮询读超时重试次数(1 表示失败后再立即重试一次,仍失败则跳过本轮)
DEVICE_POLL_RETRY_COUNT = 0
# 设备离线退避阶梯(秒)
DEVICE_POLL_BACKOFF = (10.0, 30.0, 60.0, 300.0)
# 串口帧间最小间隔基准(秒)
DEVICE_FRAME_MIN_INTERVAL = 0.01
# TCP帧间最小间隔基准(秒)
DEVICE_FRAME_MIN_INTERVAL_TCP = 0.01


def get_local_ip():
    """通过s获取本地ip."""
    for interface in netifaces.interfaces():
        addrs = netifaces.ifaddresses(interface)
        if netifaces.AF_INET in addrs:
            for link in addrs[netifaces.AF_INET]:
                ip = link["addr"]
                if not ip.startswith("127."):
                    return ip
    return "0.0.0.0"


def get_local_ip_by_socket():
    """通过socket获取本地ip."""
    hostname = socket.gethostname()
    return socket.gethostbyname(hostname)
