"""Config flow for ht bus integration."""

from __future__ import annotations

import logging
import re
from typing import Any

import probatio

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import AbortFlow, Required
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .const import (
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
    DEVICE_POLL_DEFAULT_INTERVAL,
    DEVICE_POLL_MIN_INTERVAL,
    DEVICE_STATE_POLL_ENABLED,
    DOMAIN,
)
from .ht_serial import HTSerialManager

_LOGGER = logging.getLogger(__name__)


def __validate_ip(ip) -> bool:
    pattern = r"^(\d{1,3}\.){3}\d{1,3}$"
    if re.match(pattern, ip):
        octets = ip.split(".")
        if all(0 <= int(octet) <= 255 for octet in octets):
            return True
    return False


async def validate_input(
    hass: HomeAssistant,
    data: dict[str, Any],
    current_entry: ConfigEntry | None = None,
) -> dict[str, Any]:
    """验证输入的数据."""

    connection_type = data[CONF_CONNECTION_TYPE]
    if connection_type == CONN_TYPE_TCP:
        ip: str = data[CONF_TCP_IP]
        if ip == "" or (not __validate_ip(ip)):
            raise InvalidIP

        port: int = 0
        try:
            port = int(data[CONF_TCP_PORT])
        except Exception as err:
            raise InvalidPort from err
        if port == 0:
            raise InvalidPort

        data[CONF_TCP_PORT] = port
        uniqueid = f"{ip}:{port}"
    else:
        if data[CONF_SERIAL_PORT] == "NONE":
            raise SerialError

        data[CONF_DATA_BIT] = int(data[CONF_DATA_BIT])
        data[CONF_STOP_BIT] = int(data[CONF_STOP_BIT])
        data[CONF_BAUD_RATE] = int(data[CONF_BAUD_RATE])
        uniqueid = f"serial:{data[CONF_SERIAL_PORT]}"

    data[CONF_POLL_ENABLED] = bool(
        data.get(CONF_POLL_ENABLED, DEVICE_STATE_POLL_ENABLED)
    )
    try:
        poll_interval = float(
            data.get(CONF_POLL_INTERVAL, DEVICE_POLL_DEFAULT_INTERVAL)
        )
    except (TypeError, ValueError) as err:
        raise InvalidPollInterval from err
    if poll_interval < DEVICE_POLL_MIN_INTERVAL or poll_interval > 3600:
        raise InvalidPollInterval
    data[CONF_POLL_INTERVAL] = poll_interval

    poll_changed = False
    if current_entry is not None:
        old_enabled = bool(
            current_entry.data.get(CONF_POLL_ENABLED, DEVICE_STATE_POLL_ENABLED)
        )
        old_interval = float(
            current_entry.data.get(CONF_POLL_INTERVAL, DEVICE_POLL_DEFAULT_INTERVAL)
        )
        poll_changed = (
            data[CONF_POLL_ENABLED] != old_enabled
            or abs(data[CONF_POLL_INTERVAL] - old_interval) > 1e-6
        )

    if not poll_changed:
        entries = hass.config_entries.async_entries(DOMAIN)
        for entity in entries:
            if connection_type == CONN_TYPE_TCP:
                if entity.unique_id == uniqueid:
                    raise AbortFlow(reason=f"{uniqueid}已经存在")
            elif entity.unique_id.startswith("serial:"):
                raise SerialExists

        if connection_type == CONN_TYPE_TCP:
            title = (
                f"{data['sname']}[{data[CONF_TCP_IP]}:{data[CONF_TCP_PORT]}  未连接]"
            )
        else:
            title = f"{data['sname']}[{data[CONF_SERIAL_PORT]}  未打开]"
    else:
        title = current_entry.title

    # if connection_type == CONN_TYPE_TCP:
    #     title = f"{data['sname']}[{data[CONF_TCP_IP]}:{data[CONF_TCP_PORT]}  未连接]"
    # else:
    #     title = f"{data['sname']}[{data[CONF_SERIAL_PORT]}  未打开]"

    return {"title": title}


# ExampleConfigFlow
class HTBusConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ht bus."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""

        errors = {}
        if user_input is not None:
            try:
                info = await validate_input(self.hass, user_input)

                # 将设备ID设备为唯一值,进行是否已有的检查
                connection_type = user_input[CONF_CONNECTION_TYPE]
                if connection_type == CONN_TYPE_TCP:
                    uniqueid = f"{user_input[CONF_TCP_IP]}:{user_input[CONF_TCP_PORT]}"
                else:
                    uniqueid = f"serial:{user_input[CONF_SERIAL_PORT]}"

                await self.async_set_unique_id(uniqueid)
                self._abort_if_unique_id_configured()

                return self.async_create_entry(title=info["title"], data=user_input)
            except InvalidIP:
                errors[CONF_TCP_IP] = "ip地址不正确"
            except InvalidPort:
                errors[CONF_TCP_PORT] = "端口号不正确"
            except AbortFlow as e:
                errors[CONF_TCP_IP] = f"{e}"
            except SerialError:
                errors[CONF_SERIAL_PORT] = "没有选择正确的串口"
            except SerialExists:
                errors[CONF_SERIAL_PORT] = "串口已经存在"
            except InvalidPollInterval:
                errors[CONF_POLL_INTERVAL] = "轮询间隔不正确"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.warning("Unexpected exception")
                errors[CONF_TCP_IP] = "unknown"

        serial_port_options = sorted(
            port.device for port in await HTSerialManager.async_list_ports()
        )
        if not serial_port_options:
            # 没有检测到串口时保留占位值，避免下拉框无法选择导致表单无法提交
            serial_port_options = ["NONE"]

        DATA_SCHEMA = probatio.Schema(
            {
                # 1. 单选控件,决定后续显示哪一组
                probatio.Required(
                    CONF_CONNECTION_TYPE, default=CONN_TYPE_TCP, description="通信方式"
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            {"value": CONN_TYPE_TCP, "label": "TCP 网络"},
                            {"value": CONN_TYPE_SERIAL, "label": "串口"},
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,  # 或 DROPDOWN
                    )
                ),
                # TCP 专属字段:仅当 connection_type 等于 "tcp" 时显示
                Required(
                    CONF_TCP_IP,
                    visible={"field": CONF_CONNECTION_TYPE, "value": CONN_TYPE_TCP},
                ): selector.TextSelector(),
                Required(
                    CONF_TCP_PORT,
                    visible={"field": CONF_CONNECTION_TYPE, "value": CONN_TYPE_TCP},
                ): selector.TextSelector(),
                # 串口专属字段:仅当 connection_type 等于 "serial" 时显示
                Required(
                    CONF_SERIAL_PORT,
                    default=serial_port_options[0],
                    visible={"field": CONF_CONNECTION_TYPE, "value": CONN_TYPE_SERIAL},
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=serial_port_options,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                Required(
                    CONF_CHECK_DIGIT,
                    default="NONE",
                    visible={"field": CONF_CONNECTION_TYPE, "value": CONN_TYPE_SERIAL},
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["NONE", "ODD", "EVEN", "MARK", "SPACE"],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                Required(
                    CONF_DATA_BIT,
                    default="8",
                    visible={"field": CONF_CONNECTION_TYPE, "value": CONN_TYPE_SERIAL},
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["5", "6", "7", "8"],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                Required(
                    CONF_STOP_BIT,
                    default="1",
                    visible={"field": CONF_CONNECTION_TYPE, "value": CONN_TYPE_SERIAL},
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["1", "2"],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                Required(
                    CONF_BAUD_RATE,
                    default="115200",  # 默认选中 9600
                    visible={"field": CONF_CONNECTION_TYPE, "value": CONN_TYPE_SERIAL},
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            "600",
                            "1200",
                            "2400",
                            "4800",
                            "9600",
                            "14400",
                            "19200",
                            "38400",
                            "57600",
                            "115200",
                            "230400",
                            "256000",
                            "460800",
                            "921600",
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                #########################
                #########################
                probatio.Required(
                    CONF_BUS_ID,
                    description="总线ID",
                ): int,
                probatio.Required(
                    CONF_POLL_ENABLED,
                    default=False,
                    description="开启定时轮询",
                ): selector.BooleanSelector(),
                probatio.Required(
                    CONF_POLL_INTERVAL,
                    default=float(DEVICE_POLL_DEFAULT_INTERVAL),
                    description="定时轮询间隔(秒)",
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=DEVICE_POLL_MIN_INTERVAL,
                        max=3600,
                        step=1,
                        unit_of_measurement="s",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                probatio.Optional(
                    "sname",
                    default="Chint",
                    description="名称",
                ): str,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(DATA_SCHEMA, user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> OptionsFlow:
        """Get options flow for this handler."""
        return HTBusOptionsFlowHandler(config_entry)


class InvalidPort(HomeAssistantError):
    """无效端口."""


class InvalidIP(HomeAssistantError):
    """无效的IP."""


class SerialError(HomeAssistantError):
    """串口错误."""


class SerialExists(HomeAssistantError):
    """串口已存在."""


class InvalidPollInterval(HomeAssistantError):
    """轮询间隔无效."""


class HTBusOptionsFlowHandler(OptionsFlow):
    """Handle Axis device options."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self.__config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the Axis device options."""
        connection_type = self.__config_entry.data[CONF_CONNECTION_TYPE]
        errors = {}
        if user_input is not None:
            try:
                data = {**user_input, CONF_CONNECTION_TYPE: connection_type}
                info = await validate_input(self.hass, data, self.__config_entry)
                if connection_type == CONN_TYPE_TCP:
                    uniqueid = f"{data[CONF_TCP_IP]}:{data[CONF_TCP_PORT]}"
                else:
                    uniqueid = f"serial:{data[CONF_SERIAL_PORT]}"

                self.hass.config_entries.async_update_entry(
                    self.__config_entry,
                    title=info["title"],
                    data=data,
                    unique_id=uniqueid,
                )
                return self.async_abort(reason="数据更新成功")
            except InvalidIP:
                errors[CONF_TCP_IP] = "ip地址不正确"
            except InvalidPort:
                errors[CONF_TCP_PORT] = "端口号不正确"
            except AbortFlow as e:
                errors[CONF_TCP_IP] = f"{e}"
            except SerialError:
                errors[CONF_SERIAL_PORT] = "没有选择正确的串口"
            except SerialExists:
                errors[CONF_SERIAL_PORT] = "串口已经存在"
            except InvalidPollInterval:
                errors[CONF_POLL_INTERVAL] = "轮询间隔不正确"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.warning("Unexpected exception")
                errors["base"] = "unknown"

        schema_fields: dict[Any, Any] = {}
        if connection_type == CONN_TYPE_TCP:
            schema_fields[probatio.Required(CONF_TCP_IP, description="HTBus服务IP")] = (
                str
            )
            schema_fields[
                probatio.Required(CONF_TCP_PORT, description="HTBus服务端口")
            ] = int
        else:
            serial_port_options = sorted(
                port.device for port in await HTSerialManager.async_list_ports()
            )
            current_data = user_input or self.__config_entry.data
            current_serial_port = current_data.get(CONF_SERIAL_PORT)
            if current_serial_port and current_serial_port not in serial_port_options:
                serial_port_options.insert(0, current_serial_port)
            if not serial_port_options:
                serial_port_options = ["NONE"]

            schema_fields[
                probatio.Required(CONF_SERIAL_PORT, description="串口端口")
            ] = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=serial_port_options,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )
            schema_fields[probatio.Required(CONF_CHECK_DIGIT, description="校验位")] = (
                selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["NONE", "ODD", "EVEN", "MARK", "SPACE"],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            )
            schema_fields[probatio.Required(CONF_DATA_BIT, description="数据位")] = (
                selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["5", "6", "7", "8"],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            )
            schema_fields[probatio.Required(CONF_STOP_BIT, description="停止位")] = (
                selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["1", "2"],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            )
            schema_fields[probatio.Required(CONF_BAUD_RATE, description="波特率")] = (
                selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            "600",
                            "1200",
                            "2400",
                            "4800",
                            "9600",
                            "14400",
                            "19200",
                            "38400",
                            "57600",
                            "115200",
                            "230400",
                            "256000",
                            "460800",
                            "921600",
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            )

        schema_fields[probatio.Required(CONF_BUS_ID, description="HTBus总线ID")] = int
        schema_fields[
            probatio.Required(CONF_POLL_ENABLED, description="开启定时轮询")
        ] = selector.BooleanSelector()
        schema_fields[
            probatio.Required(CONF_POLL_INTERVAL, description="定时轮询间隔(秒)")
        ] = selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=DEVICE_POLL_MIN_INTERVAL,
                max=3600,
                step=1,
                unit_of_measurement="s",
                mode=selector.NumberSelectorMode.BOX,
            )
        )
        schema_fields[
            probatio.Optional("sname", default="Chint", description="名称")
        ] = str

        DATA_SCHEMA = probatio.Schema(schema_fields)

        suggested_values = dict(user_input or self.__config_entry.data)
        suggested_values.setdefault(CONF_POLL_ENABLED, DEVICE_STATE_POLL_ENABLED)
        suggested_values.setdefault(
            CONF_POLL_INTERVAL, float(DEVICE_POLL_DEFAULT_INTERVAL)
        )
        if connection_type == CONN_TYPE_SERIAL:
            for key in (CONF_DATA_BIT, CONF_STOP_BIT, CONF_BAUD_RATE):
                if key in suggested_values:
                    suggested_values[key] = str(suggested_values[key])

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                DATA_SCHEMA, suggested_values
            ),
            errors=errors,
        )
