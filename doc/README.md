# Home Assistant 正泰 CHINT AC PLC 集成

**chint_ac_plc** 是一个面向 **Home Assistant** 的正泰（CHINT）智能照明与开关总线集成。它通过TCP或串口与正泰交流Modbus网关连接，将总线上的调光驱动、开关面板、继电器模块和人体感应传感器本地接入 Home Assistant，实现状态实时上报与设备控制，无需依赖任何云端服务。

---

## 安装方法

> Home Assistant 版本要求：
>
> - Core ≥ 2026.12.0
> - Operating System ≥ 18.4


### 方法 1：通过 HACS（推荐）

1. 打开 Home Assistant，进入 **设置** -> **Marketplace**。
2. 点击右上角的 **从链接添加**。
3. 输入本仓库地址 `https://github.com/JianZhouYang/ha_chint_ac_plc`，类别选择 **Integration**。
4. 添加后在 Marketplace 列表中搜索 `CHINT AC PLC` 并下载，完成后重启 Home Assistant。

### 方法 2：通过 [Samba](https://github.com/home-assistant/addons/tree/master/samba) 或 [FTPS](https://github.com/hassio-addons/addon-ftp) 手动安装

1. 下载本仓库（无法访问 GitHub 时，可使用 [备用下载地址](https://git.prospera.cn/release/software/-/raw/main/ha_chint_ac_plc.zip)），解压后将 `custom_components/chint_ac_plc` 文件夹完整拷贝至 Home Assistant 的 `config/custom_components` 文件夹下，最终路径为 `/config/custom_components/chint_ac_plc/`。
2. 确认 Home Assistant 已安装集成依赖 `serialx==1.15.1`（Home Assistant 会在加载集成时按 `manifest.json` 的 `requirements` 自动安装）。
3. 重启 Home Assistant。

> 若使用串口方式接入，请确保 Home Assistant 运行环境能够访问对应的串口设备（如 `/dev/ttyUSB0`），并具备相应读写权限。
>
> 集成需要与 Windows 上的正泰PLC调试工具通信，请确保 Home Assistant 所在主机开放以下端口：**UDP 9529**（组播地址 `224.0.1.11`）用于网关发现，**TCP 9900** 用于设备添加/删除与网关信息查询。

---

## 配置说明

进入 **设置 (Settings)** → **设备与服务 (Devices & Services)** → **添加集成 (Add Integration)**，搜索并选择 **`CHINT AC PLC`**，填写正泰交流 Modbus 网关设备的信息。

网关的 IP、端口、串口参数、子网 ID 等信息可通过正泰交流 Modbus 网关调试软件获取：点击下载 [正泰交流 Modbus 网关调试软件](https://git.prospera.cn/release/software/-/raw/main/HA_AC_PLC_TOOL.zip)。

### 修改配置选项

在集成条目菜单中选择 **配置** 即可修改上述参数（通信方式除外）：

- TCP 的 IP/端口发生变化时，集成会自动断开并重新建立连接。
- 串口参数发生变化时，会自动关闭旧串口并重新打开。
- 轮询开关或轮询间隔修改后立即热生效，无需重启 Home Assistant。

### 添加设备

集成不会主动扫描总线上的设备，可通过以下两种 Windows 工具与 Home Assistant 协同添加（运行工具的电脑需与 Home Assistant 处于同一局域网）：

#### 方式 1：正泰PLC调试工具

在 Windows 电脑上使用正泰PLC调试工具添加设备，具体推送方式详见正泰PLC调试工具说明文档。


#### 方式 2：HA交流PLC集成调试工具

也可以使用独立工具 HA交流PLC集成调试工具 完成设备推送：

1. 点击下载 [HA交流PLC集成调试工具](https://git.prospera.cn/release/software/-/raw/main/HA_AC_PLC_TOOL.zip) 并解压运行。
2. 设备添加方法详见压缩包内说明文档。

> 多个配置条目之间不允许存在相同 `uuid` 的设备，避免实体重复。

---

## 常见问题

- **配置条目一直显示“未连接 / 未打开”？**

  检查 TCP 网关 IP 与端口是否可达、网关是否已上电；串口方式请确认串口设备路径与参数（波特率、校验位、数据位、停止位）与总线一致。TCP 客户端每 5 秒自动尝试重连。

- **添加集成时串口下拉框只有 `NONE`？**

  说明 Home Assistant 当前环境未检测到可用串口。请确认设备已挂载到容器/宿主机，并检查当前用户权限；没有串口时保持选择 TCP 即可。

- **集成配置成功但没有生成实体？**

  集成需要先通过 Windows 上的正泰PLC调试工具推送设备清单。确认电脑与 Home Assistant 在同一局域网，且 `9900` TCP 端口与 `224.0.1.11:9529` 组播未被防火墙或其他程序占用。

- **开启轮询后状态仍不更新？**

  确认“开启定时轮询设备状态”已启用，且轮询间隔设置合理。设备型号需在轮询寄存器映射表内；日志中会输出每轮轮询的设备数量、耗时和下一周期，可据此排查应答超时问题。

- **修改配置后连接没有变化？**

  TCP/串口连接参数修改后会自动重连；仅修改“定时轮询”相关选项时会热更新轮询器，不会影响现有连接。

- **如何彻底清除某个条目的设备数据？**

  可通过 PC 工具发送清空设备指令；删除集成条目时，集成会同时清理该条目缓存和持久化设备文件。

---

## 相关链接

- 仓库地址：<https://github.com/JianZhouYang/ha_chint_ac_plc>
- 问题反馈：<https://github.com/JianZhouYang/ha_chint_ac_plc/issues>
