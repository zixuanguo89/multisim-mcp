# Multisim MCP 模电实验版

**简体中文** · [English](README.en.md)

一个非官方的 NI Multisim 本地 MCP 集成，重点是让 AI 助手画出接线清楚、便于检查的原理图。支持编辑原生工程、运行交互仿真和数值分析。

本分支基于 [Arthyra/multisim-mcp v0.8.0](https://github.com/Arthyra/multisim-mcp/tree/v0.8.0)，增加面向模电实验的直流扫描、波形测量和仪器工具。版本变更和实机验证见[更新记录](CHANGELOG.md)。

[安装](#安装) · [打开快速开始](QUICKSTART.md#简体中文)

## 安装

需要 64 位 Windows、已激活的 32 位 NI Multisim 14.3.3 Patch 3（`multisim.exe` 文件版本 `14.3.1500.0`）、64 位 Python 3.11 或以上，以及 32 位 CPython 3.12。首次安装需要联网下载依赖。 [Python 下载](https://www.python.org/downloads/windows/) · [Multisim 兼容性](QUICKSTART.md#multisim-143-compatibility)

1. 在 GitHub Release 中下载 **Source code (zip)** 并解压。也可以用 Git 获取同一版本。 [GitHub Releases](https://github.com/zixuanguo89/multisim-mcp/releases)

   ```powershell
   git clone --branch v0.8.2-lab.1 https://github.com/zixuanguo89/multisim-mcp.git
   Set-Location multisim-mcp
   ```

2. 在包含 `install.ps1` 的目录打开 PowerShell，运行安装与诊断命令。

   ```powershell
   .\install.ps1
   .\.install\gateway\Scripts\multisim-unified-mcp.exe --config .install\multisim.local.toml --doctor
   ```

   安装器默认将网关、Native 和 COM 装到 `.install`。如果无法自动找到 Python，可用 `py -0p` 查看已注册的解释器，再传入 `-Python64`、`-Python32` 的完整路径。Multisim 装在自定义目录时，传入 `-MultisimPath`，指向包含 `multisim.exe` 的目录。诊断结果中 `ok: true` 表示安装检查通过。

3. **连接 Codex。** 将生成的 `.install\multisim.client.toml` 中的整段 `[mcp_servers.multisim_unified]` 合并到 `%USERPROFILE%\.codex\config.toml`。如果已存在同名段，替换该段。重新连接 MCP 或重启客户端，再调用 `gateway_status`，确认 Native 和 COM 的 `reachable` 都为 `true`。其他支持 stdio 的客户端可使用同一配置片段里的 `command` 和 `args`。

离线 `.ms14` 转换、表计参数修改和从网表生成原理图需要另外配置 Node.js 编解码器。原理图生成还需要从本机授权 Multisim 样例生成的元件模板。离线仿真需要 ngspice，可在 `multisim.local.toml` 的 `[com.env]` 中用 `MULTISIM_MCP_NGSPICE` 指定可执行文件。 [仪器与原理图设置](QUICKSTART.md#lab-instruments-and-schematic-setup) · [离线作业与 ngspice](QUICKSTART.md#persistent-job-queue)

## 原理图布线

- **先按引脚摆位，再规划走线。** 整图规划可按网络推断器件分组，也支持手动分组和锁定位置。工具比较不同摆位和走线通道，尽量减少折弯、交叉和过密的平行线。
- **同一网络共用主干。** 新接线可以在同一次编辑中生成导线和原生分叉接点。已有电路可局部重排，并把交叉、重叠或长距离贴得过近的邻线一起纳入比较。
- **应用前可预览，应用后核对。** 在同一工作副本内比较候选方案，应用后核对引脚所属网络并检查碰撞。需要看差异时，可以导出同尺度的前后图。操作见[原理图排版与布线](QUICKSTART.md#原理图排版与布线)。

## 原生编辑与仿真

- **编辑原理图。** 从 Multisim 主数据库查找并放置指定型号的器件，保存可编辑的 `.ms14`，用原生网表核对电气连接。
- **自动核对数字电路。** 运行 Multisim 的交互仿真（手动启动的快捷键是 F5），逐组拨动开关，在指定仿真时间后读取实际灯态并对照真值表，最后恢复开关原位。
- **测电压、看波形。** 优先用 Native 后端运行直流工作点、直流扫描、瞬态或交流分析并读取结果。需要 COM 专用能力、跨后端复核或明确要求用 COM 时，可以把当前工程保存后交给 COM，网关会核对两个后端操作的是同一份文件。

## 模电实验工具

- `native_run_dc_sweep` 按原理图位号扫描独立电压源或电流源，输出 RAW 和 CSV。`native_start_experiment` 提交后台扫参，支持状态查询、取消、列表和重试。Native 与 COM 独立任务可以并行，单个工程会话仍串行，同一会话仅运行一个后台实验。服务重启后的实验需手动检查并重试，见[后台实验与并行](QUICKSTART.md#后台实验与并行)。
- `native_measure_waveform` 读取峰峰值、频率、RMS 及指定频点的增益和相位。`native_measure_lab_response` 计算相对通带峰值的截止频率和带宽，或测量瞬态 10–90% 上升／下降时间。`native_read_lab_meter` 支持差分电压、电流和 RMS 读数，`native_export_lab_plot` 导出波形或波特图。
- `native_run_grapher` 运行保存的 AC、瞬态或参数扫描并截取原生结果页。`native_export_grapher` 可再次截取当前页。用 `native_configure_grapher_outputs` 选择信号。见[原生出图与万用表](QUICKSTART.md#native-grapher-and-multimeter)。
- 先保存工程，再用 `com_list_lab_instruments` 查看仪器。`com_configure_lab_instrument` 把函数发生器、示波器或已有万用表的设置写入新副本。离线工程转换可用 com_decode_ms14_file 与 com_encode_ms14_file。打开副本后用 `native_capture_lab_panel` 截取真实面板，或用 `native_read_multimeter_panel` 读取万用表数值和单位。
- 按网表生成原理图用 `com_create_schematic_from_netlist`。安装和配置编解码器及本地模板包的步骤见[仪器与原理图工具](QUICKSTART.md#lab-instruments-and-schematic-setup)。

## 兼容性与限制

- 实机支持 64 位 Windows 上的 32 位 NI Multisim `14.3.3.0`，其中 `multisim.exe` 的文件版本为 `14.3.1500.0`。安装器检查文件版本，Native 运行前校验关键模块的指纹。补丁和发行版的验证范围见[兼容性矩阵](QUICKSTART.md#multisim-143-compatibility)。
- 自动拨开关和读灯支持 `INTERACTIVE_DIGITAL_CONSTANT` 与 `PROBE_DIG_RED`。真值表工具按固定仿真时间采样，时序特性需单独验证。
- 布线规划会比较有限的候选方案。建议在工程副本上审阅结果，检查复杂反馈、电源和人工布线区域。
- COM 数值分析通过 Windows 自动化接口执行。保存用例的逻辑判定适用于输入保持固定的组合电路。Native 和 COM 各自在独立进程中运行，通过一个 stdio MCP 入口接入。

## 文档与上游

[快速开始](QUICKSTART.md#简体中文)包含诊断、示例与验证步骤。[AGENTS.md](AGENTS.md)说明如何检查电路和保护原工程。

DeepSeek Harness 可通过仓库内的适配插件连接本机网关。安装和设置见 [Harness 适配插件](integrations/deepseek-harness/README.md)。

[Multisim Native MCP v0.5.4](https://github.com/y-wi/multisim-native-mcp/tree/v0.5.4) 提供原生编辑、检查和仿真。[Multisim MCP v1.3.1](https://github.com/yxy050208/multisim-mcp/tree/v1.3.1) 提供 COM 数值分析。本项目在两者之上增加整图排版与布线、交互仿真的逐行真值表判定，以及同一文件的工程交接。

## 许可证

网关采用 [MIT 许可](LICENSE)。使用时需要自行安装并激活 Multisim。Frida、非公开接口和上游依赖见[第三方声明](THIRD_PARTY_NOTICES.md)。
