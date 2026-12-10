# 快速开始 · Quick start

[简体中文](#简体中文) · [English](#english) · [共用命令与参数示例 / Shared examples](#shared-examples)

## 简体中文

### 安装要求

- 64 位 Windows 上已安装并激活 32 位 NI Multisim。实机支持产品版本 `14.3.3.0`（Patch 3），可执行文件版本 `14.3.1500.0`，并且需要通过模块指纹校验。其他构建见[兼容性矩阵](#multisim-143-compatibility)。
- 网关需要 64 位 Python 3.11 或以上，实测使用 3.13。两个后端需要 32 位 CPython 3.12。[Python 下载](https://www.python.org/downloads/windows/)
- 安装时联网下载 [Native 0.5.4](https://github.com/y-wi/multisim-native-mcp/releases/tag/v0.5.4)、[COM 1.3.1](https://pypi.org/project/multisim-mcp/1.3.1/)和锁定的依赖。

### 安装并连接

在仓库目录打开 PowerShell，执行[安装命令](#install-and-diagnose)。安装器默认使用 `python`，也会尝试从 `py` 找到 64 位 Python 3.13。它用 `py -3.12-32` 查找 32 位解释器。可用 `-Python64` 和 `-Python32` 指定相应的 `python.exe`，用 `-MultisimPath` 指定含有 `multisim.exe` 的目录。

默认在 `.install` 下建立三个隔离环境。把生成的 `multisim.client.toml` 配置段复制到 MCP 客户端。其他 stdio 客户端也可使用其中的命令和参数。可用 `-InstallDir` 改安装位置。重跑会复用位数和版本符合要求的环境，更新锁定依赖与网关，保留已存在的 `multisim.local.toml`。

### 安装诊断

执行[诊断命令](#install-and-diagnose)，获得可分享的 JSON 报告。Native 的 `basic_ok` 表示基础运行环境通过检查，`f5_logic_compatible` 表示 F5 开关和指示器扩展通过检查，COM 的 `runtime.ok` 表示工作进程和注册状态通过检查。顶层 `ok` 表示完整安装通过，包括 COM 同步采样接口。失败项有相应的原因或检查字段。诊断无需打开工程，也不会实际运行仿真。

客户端里的 `gateway_status` 用 `available` 表示后端会话仍连接，用 `reachable` 表示在 0.5 秒内收到 MCP ping 回复。后端忙时可能仍连接但未及时应答。当前会话保留启动时发现的工具列表，断线后调用该后端的工具会返回 `backend_unavailable`。修复后重启网关即可重新发现工具。

### 第一个电路

1. 用 `native_create_circuit` 创建空白工程。编辑现有工程时，先用 `native_open_copy` 创建源文件的工作副本。两种工具省略 `output_path` 时都在系统临时目录创建工程。要把这份副本交给 COM，请关闭后通过 `native_open_circuit` 重新打开副本。
2. 用 `native_search_library` 按型号搜索元件。以 `74LS153N` 为例，可选 `TTL / 74LS` 条目。将库条目的型号、组和系列传给 `native_place_component`，再按实际引脚名接线。
3. 用 `native_get_circuit_state` 核对引脚和隐藏供电，用 `native_check_netlist` 检查电气连接。用 `native_check_layout` 检查图面，再保存工程。需要交付图面时，用 `native_export_image` 导出。
4. 数字逻辑先做[交互仿真](#验证-f5-数字逻辑)。数值分析先停止交互仿真，再用 `native_run_analysis` 跑工作点或瞬态，或用 `native_run_ac_sweep` 做交流扫频。将返回的 `raw_path` 交给 `native_read_waveform` 读取采样点。

### 工作副本与交付

每项任务只建一个临时工作副本。摆位和走线方案在内存中比较，确需导出的检查图放在同一临时目录。每种要求交付的电路只保留一个主工程文件，后续修订沿用该文件名。交付目录只放成品和用户需要的报告、图片或测试结果。用 `native_save_copy` 把成品保存到指定位置。直接编辑模式另存成品后，网关会移除原先由它创建的临时文件。如果成品保存后仍在编辑副本模式，以 `save_changes: false` 和 `discard_copy_path` 关闭，网关会清理它自己创建的工作文件。客户端明确指定的路径由客户端管理。回复中列出成品的准确路径。

### 原理图排版与布线

按参考图复刻时，可在 Codex 中调用随附的 [`$multisim-reference-routing`](skills/multisim-reference-routing/SKILL.md)。已有导线可把原生导线 ID 和起点到终点的正交拐点坐标作为 `routes` 交给 `native_preview_reference_routing`。坐标是原生图纸坐标，不是截图像素；现有端点和接点位置不变，不会添加新支路。预览返回可用的 `plan_id` 后，在同一工作副本调用 `native_apply_layout_plan`，核对后另存。

先调用 `native_export_image`，省略 `output_path`，直接查看整张原理图。确定哪段线绕行、哪个接点挤在一起、哪些器件移位能拉直走线，再选择布线工具。调整后复看整图，细节看不清时传 `region` 放大。预览会直接返回 MCP 图片并清理临时文件。需要保存成品图时才传 `output_path`。如果客户端没有把图片交给模型，可用它的图片查看器打开导出的 PNG，或说明图面尚待复核。网表和布局诊断用于验证连接和定位问题。

整理整张原理图时，在工程副本上调用 `native_plan_sheet_layout`。用 `blocks` 给输入、逻辑、输出和反馈等功能块各列一组器件编号，如 `{"inputs":["K1","K2"],"logic":["U1"],"outputs":["Y1","Y2"]}`。工具比较成组移动、端子对齐和原位重布线，可用 `fixed_refs` 锁定摆位，或用 `canvas: [宽, 高]` 扩大图纸。指定 `supply_load_pins` 时，工具还会尝试把所选负载接到已有的同网主线，单独报告供电支路的变化。推荐方案返回 `plan_id`，可用 `native_apply_layout_plan` 一次应用，需要时可导出前后图。没有推荐方案时，工具会列出候选的指标和冲突，供调整功能块划分后再试。

可省略 `blocks`，让整图工具按原生网络和器件所在的行列推断成组器件。返回值会列出推断分组，必要时可显式指定。`native_plan_sheet_layout` 会把竞争同一片区域的导线一起试排，也会试着收紧没有器件、标签或导线拐点的走廊，保留穿过该走廊的导线顺序。

刚放完元件时，可以用 `planned_nets` 先预览摆位和进线通道，例如 `{"addr0":[["K1","OUT"],["U1","A"]]}`。每个网络先写驱动引脚，再写负载引脚。工具比较引脚对齐、相邻开关错列与共用进线区域，返回预计的 `planned_routes`。设置 `wire_planned_nets: true` 后，应用 `plan_id` 会一起完成摆位和原生接线，并在分叉处创建接点。默认只应用摆位和已有导线的调整。候选方案在内存中比较，复用一个工作副本，确认后再保存成品。要丢弃并关闭临时副本，调用 `native_close_copy` 并传入 `save_changes: false` 和副本的绝对路径 `discard_copy_path`，再清理或复用该路径。计划中每个引脚只能属于一个网络，并且在当前图面上是空闲的。

用 `blocks` 将需要协调摆位的器件列入候选。推荐方案须通过元件、标注及异网重叠检查，并避免增加长距离贴线。如果找不到合格方案，`tradeoffs` 会列出最接近的候选及需要处理的问题。可据此改变分组、锁定位置或扩大画布再试。

多引脚网络可改用就近分支，标注挡线时会尝试移动标注。仍有走不通的分支时，查看候选中的 `unrouted_connections`，按网络名和两端引脚定位。按原图抄录的网络还可传给 `native_verify_schematic_nets` 的 `expected_nets`，在保存并重开后复核断网、误并、悬空和多接的引脚。原图网络名可以和 Multisim 自动编号不同。仅核对局部时可设 `strict: false`，允许指定网络上存在其他引脚。

如果是两根线反复交叉（`repeated_wire_crossing`），用返回的 `wire_ids` 调用 `native_plan_local_routing`，设置 `include_neighbors: true` 可将竞争通道的邻线纳入比较。如果是多线在同一区域扎堆交叉（`crowded_crossing_region`），将该区域至多 16 根线的 `wire_ids` 传入 `native_plan_local_placement`。工具会从线端推断可移动的器件和接点，并和只改线的方案比较。用 `fixed_refs` 锁定要保留位置的器件。

<details>
<summary>局部摆位、接线与图面检查工具</summary>

摆件时先对齐常用连线的端子，再走直线或短折线。用 `native_simplify_branches` 预览可合并的共用主线，用 `native_simplify_wiring` 预览可减少的拐弯。两者均可用 `apply: true` 应用。`placement_refs` 可让后者估算选定元件的端子对齐收益。用 `native_upright_labels` 修正已有的镜像标签。

对绕行较远的线，指定 `wire_ids` 和 `include_obstacle_routes: true` 可在整理时比较上游避障候选。也可用 `native_plan_wire_route` 单独预览。遇到因摆位造成的绕线，先按引脚位置调整相关元件，再按新端子位置重走受影响的线。`native_check_layout` 的 `label_move_hints` 提供邻近空位建议，用 `native_move_component_label` 应用选中的建议。

走线整理依次比较异网重叠、点状交会、拐弯和线长。用 `native_plan_component_group` 预览选定元件的等距行列。应用元件移动并整理受影响的线后，再调用一次预览统一的位号和参数标注位置。

`native_check_layout` 会报告贴着符号外框、穿过其他引脚引线或间隙不足的导线，类型为 `wire_symbol_clearance`。`native_simplify_wiring` 优先避让这些区域，允许正常向外接出的引脚引线。

如果反馈、供电或时钟线互相占用通道，可用 `native_plan_local_routing` 一起比较。传入 `wire_ids` 或 `component_refs` 选择 1 到 16 根线。工具保留接点和引脚，比较局部走线方案，`apply: true` 应用排名第一的方案并核对端子归属。

如果固定引脚后仍有绕线，用 `native_plan_local_placement` 同时比较摆位和走线。传入 `movable_refs`，可加 `movable_junction_ids` 指定允许移动的接点。结果中的 `fixed` 是固定摆位时的最佳走线，`candidates` 给出可移动方案的局部和整页指标。

用 `native_preview_ordered_wiring` 批量规划相向引脚，例如 `pairs: [[['K1','2'],['U1','1D']],[['K2','2'],['U1','2D']]]`。`reserved_columns` 为其他用途预留转弯列，`supply_load_pins` 可同时把负载挂到已有供电主线。两种预览都返回 `plan_id`，用 `native_apply_layout_plan` 一次应用。在同一原理图上应用，工具会核对端子归属和图面，检查失败时撤销。可传入绝对 `image_prefix` 与可选 `region` 导出同尺度前后图。

同一供电支路的接点和导线都需要重新摆放时，用 `native_plan_parallel_trunk`。传入 `load_pins`，例如 `{"R1": "1", "R2": "1"}`。工具从原生连接识别同网、单入口的分支。设置 `reuse_existing: true` 可搜索已存在的同网主线，把负载直接挂到主线上。用 `apply: true` 应用，工具会核对原生端子归属。

用 `native_compare_placements` 比较相互连接元件的几套摆位。`candidates` 可以传入 `{"靠近": {"U4": [0, -81]}, "分开": {"U4": [18, 0]}}`，也可以把当前接点 ID 和偏移量加入方案。工具只读，会比较引脚进线方向、元件间距和走线，并报告无法重走的导线。选定方案后，在 `native_edit_batch` 中用 `move_component_preserving_wiring` 和 `move_junction` 移动，再按实际端点位置应用 `route_wire`。

如果两排相对的引脚之间有多路并行分支，可以只传 `component_refs`，让 MCP 自动提出摆位。选择两级芯片、支路元件及希望随动的串联元件。`detected_lanes` 列出分支，`module_delta` 报告交会和拐弯等指标的变化，`label_moves` 提供建议标注位置。应用后可用相同的 `region` 和 `dpi` 导出前后图。

</details>

### 验证 F5 数字逻辑

用 `native_verify_f5_cases` 逐组核对实际灯态，见 [F5 参数示例](#f5-input)。所有行应使用同一组开关与指示灯名称。工具在每次拨动后等待指定的仿真时间，再读取一次灯态。这个时间条件不判断输出是否稳定。超时会停止后续用例，灯态不确定会单独标为 `indeterminate`。

仅支持 Multisim 自带的 `INTERACTIVE_DIGITAL_CONSTANT` 与 `PROBE_DIG_RED`。工具在结束时恢复开关，只停止它自己启动的仿真。原本暂停的仿真需先手动恢复或停止。单独操作时可用 `native_control_interactive`、`native_set_logic_input` 与 `native_read_logic_indicators`。这些工具直接调用 Multisim 的交互事件，无需操作桌面鼠标或键盘。

<details>
<summary>手动安装、工程交接与回归测试</summary>

#### 手动安装

为三个 Python 环境分别安装 [requirements](requirements/) 中对应的锁定文件，再安装网关包，见[手动安装命令](#manual-install)。复制 [multisim.example.toml](multisim.example.toml) 为 `multisim.local.toml`，填写解释器绝对路径。自定义 Multisim 目录填写 `[native.env]` 中的 `MULTISIM_NATIVE_INSTALL`，客户端使用 `multisim-unified-mcp --config` 指向这份配置。

#### 将工程交给 COM

需要 COM 专有能力、跨后端复核或明确指定 COM 时，把当前正在编辑、允许覆盖保存的 `.ms14` 绝对路径传给 `handoff_to_com`。网关核对文件，依次停止交互仿真、保存、释放 Native、连接 COM 并打开同一文件。成功结果包含 `saved_path` 和 `opened_path`。失败时查看 `stage`、各步骤的确认字段和 `recovery`。取消或超时后，当前步骤可能已经执行，请核实文件和当前会话再重试。继续原生编辑前断开 COM。

用 `com_enum_outputs` 查询电压信号，再按需用 `com_run_transient` 等工具。可选 XML 编解码见 [COM 上游安装说明](https://github.com/yxy050208/multisim-mcp/blob/v1.3.1/mcp_server/README.md#install)。

#### 批量验证已保存的逻辑用例

用 `com_verify_logic_cases` 验证已经设好恒定输入的 `.ms14`，见 [COM 参数示例](#com-input)。一个用例的所有输出来自同一次瞬态仿真，使用同一采样时刻的末点。默认 TTL 阈值为 ≤0.8 V 低电平、≥2.0 V 高电平，中间电压不通过。按传播时间设置 `duration_s`。此工具用于组合逻辑，不能代替时序验证。自定义 COM 启动命令若缺少同步多通道接口，仍可验证单输出。

#### 连接现有原理图窗口

有多个编辑器时用 `native_attach` 指定进程 ID 和工程索引。用 `native_list_projects` 查看项目。编辑器发现会跳过 `/SimServer` 进程。

#### 回归测试

[CI](.github/workflows/ci.yml) 运行无需 Multisim 的单元和 MCP 协议测试。实机回归需要授权的 Multisim 和自己的工程夹具，脚本只操作临时副本。关闭其他 Multisim 原理图窗口后，参照[测试命令与夹具](#tests)运行。

</details>

## English

### Requirements

- 64-bit Windows with an activated 32-bit NI Multisim installation. The tested product version is `14.3.3.0` (Patch 3), with executable file version `14.3.1500.0` and matching module fingerprints. See the [compatibility matrix](#multisim-143-compatibility) for other builds.
- 64-bit Python 3.11 or later for the gateway (tested on 3.13) and 32-bit CPython 3.12 for both backends. [Python downloads](https://www.python.org/downloads/windows/)
- Internet access to install the pinned [Native 0.5.4](https://github.com/y-wi/multisim-native-mcp/releases/tag/v0.5.4), [COM 1.3.1](https://pypi.org/project/multisim-mcp/1.3.1/), and runtime dependencies.

### Install and connect

Open PowerShell in the repository and run the [install command](#install-and-diagnose). The installer tries `python` and can fall back to the launcher for 64-bit Python 3.13. It uses `py -3.12-32` to find 32-bit Python. Supply explicit executables using `-Python64` and `-Python32`. Use `-MultisimPath` for a custom directory containing `multisim.exe`.

The installer creates three isolated environments under `.install` by default. Copy the generated `multisim.client.toml` fragment into your MCP client or use its command and arguments in another stdio client. Use `-InstallDir` to change the location. Rerunning reuses environments with a valid Python architecture and version, updates pinned dependencies and the gateway, and preserves existing `multisim.local.toml`.

### Installation diagnosis

Run the [diagnostic command](#install-and-diagnose) for a shareable JSON report. Native's `basic_ok` reports base runtime compatibility and `f5_logic_compatible` covers the F5 switch and indicator extension. COM's `runtime.ok` covers worker compatibility and registration. Top-level `ok` covers the full installation, including synchronized COM sampling. Check the corresponding reason or check field on failure. Diagnostics do not open a circuit or run a simulation.

In `gateway_status`, `available` means the backend session is still connected. `reachable` means it answered an MCP ping within 0.5 seconds. A busy backend can remain connected and miss that deadline. The session keeps the tool list discovered at startup. Calls to a disconnected backend return `backend_unavailable`. Restart the gateway after fixing the backend to discover its tools again.

### First circuit

1. Use `native_create_circuit` for a blank project. Before editing an existing project, use `native_open_copy`. Both tools create a project in the system temp directory when `output_path` is omitted. To hand that copy to COM, close it and reopen the copy with `native_open_circuit` first.
2. Find exact parts with `native_search_library`. For example, `74LS153N` has a `TTL / 74LS` entry. Pass the name, group, and family to `native_place_component`, then wire the actual pins.
3. Inspect pins and hidden supplies with `native_get_circuit_state`. Use `native_check_netlist` to verify connectivity and `native_check_layout` to inspect the drawing before saving. Use `native_export_image` if a schematic image is part of the deliverable.
4. Check digital logic using [interactive simulation](#verify-live-f5-logic). For numerical analysis, stop interactive simulation, then use `native_run_analysis` for operating point or transient analysis, or `native_run_ac_sweep` for AC. Pass the returned `raw_path` to `native_read_waveform` to read samples.

### Working copies and deliverables

Use one temporary working copy per task. Compare placement and routing in memory and keep any inspection images in the same temporary directory. Deliver one main project per requested circuit or method and keep its filename on later revisions. Use the delivery directory for final projects and requested reports, images, or test results. Use `native_save_copy` to save the final project to its delivery path. In direct mode, saving to the delivery path removes the gateway-created temporary source. In comparison-copy mode, close the scratch tab with `save_changes: false` and `discard_copy_path` so the gateway can remove its own temporary working file. The client manages any paths it explicitly chose. Give the exact paths of the final files.

### Schematic layout and routing

To recreate a reference image, use the companion Codex skill [`$multisim-reference-routing`](skills/multisim-reference-routing/SKILL.md). For existing wires, pass native wire IDs and source-to-target orthogonal waypoints as `routes` to `native_preview_reference_routing`. Use native sheet coordinates, not screenshot pixels. Endpoints and junction positions stay fixed; no new branches are added. If the preview issues a `plan_id`, call `native_apply_layout_plan` on the same working copy, verify it, and save separately.

Call `native_export_image` without `output_path` to view the complete schematic before choosing what to move or reroute. Identify detours, crowded junctions, and leads that a part move could straighten. Review the complete drawing again after editing and use `region` for details. The preview returns an MCP image and removes the temporary render. Supply `output_path` when you need an exported image file. If the client does not pass images to the model, use its image viewer to open the exported PNG or report that visual review is pending. Use netlist and layout checks to verify connectivity and locate problems.

To lay out an entire schematic, call `native_plan_sheet_layout` on a working copy. Use `blocks` to name functional groups of part references, for example `{"inputs":["K1","K2"],"logic":["U1"],"outputs":["Y1","Y2"]}`. The tool compares block moves, terminal alignment, and rerouting in place. Use `fixed_refs` to lock parts and `canvas: [width, height]` to enlarge the sheet. With `supply_load_pins`, the tool also tries to connect the selected loads to an existing rail on their net and reports that branch's changes separately. Apply the recommended `plan_id` with `native_apply_layout_plan` and export matched before/after images if needed. If no candidate improves the current layout, use the candidate metrics and conflicts to revise the block grouping.

You can omit `blocks` to infer groups from native connectivity and aligned component rows or columns. The preview reports those groups so you can override them. `native_plan_sheet_layout` tries alternative routes jointly for wires competing in the same area. It also tries narrowing corridors free of parts, labels, and turns while preserving the order of the wires through them.

The planner can try nearby branches for multi-pin nets and move labels that block a route. See `unrouted_connections` for the net and endpoints of any remaining unrouted branch. To compare a saved and reopened circuit with a reference, pass the original pin groups as `expected_nets` to `native_verify_schematic_nets`. Reference names may differ from the native net names. For a partial comparison, set `strict: false` to allow other terminals on the specified nets.

After placing parts, pass `planned_nets`, for example `{"addr0":[["K1","OUT"],["U1","A"]]}`, to preview placement and routing before wiring. List the driving pin first, followed by the load pins. The planner compares pin alignment, staggered switch positions, and shared routing space. With `wire_planned_nets: true`, applying the reviewed `plan_id` places and wires the sheet in one native edit with junctions at shared branches. By default, the plan only applies placement and changes to existing wires. Compare candidates in memory and reuse one working copy until you save the final design. To discard the scratch tab, call `native_close_copy` with `save_changes: false` and its absolute `discard_copy_path` before removing or reusing the file. Each planned pin must be free and belong to a single planned net.

Use `blocks` to include parts that need coordinated placement. Recommended candidates must clear symbols and labels, keep separate nets from overlapping, and avoid increasing long stretches of crowded parallel lines. If none qualifies, `tradeoffs` reports the closest candidates and the issues to resolve. Adjust the blocks, fixed positions, or canvas and preview again.

For `repeated_wire_crossing`, pass its `wire_ids` to `native_plan_local_routing` with `include_neighbors: true` to compare competing tracks. For `crowded_crossing_region`, pass up to 16 of the region’s `wire_ids` to `native_plan_local_placement` to infer movable parts and junctions and compare their routes with fixed placement. Use `fixed_refs` to lock parts.

<details>
<summary>Local placement, wiring, and inspection tools</summary>

Align frequently connected pins before routing. Preview shared trunks with `native_simplify_branches` and bend reductions with `native_simplify_wiring`. Set `apply: true` to apply either set of changes. The `placement_refs` option estimates alignment benefits for selected parts. Use `native_upright_labels` to repair existing mirrored labels.

For long detours, pass `wire_ids` and `include_obstacle_routes: true` to compare upstream obstacle-routing candidates. Use `native_plan_wire_route` for a standalone preview. When placement creates a detour, move the relevant components first, then reroute from the updated pin coordinates. `native_check_layout` returns nearby clear label positions in `label_move_hints`. Apply selected suggestions with `native_move_component_label`.

Route cleanup prioritizes overlap between distinct nets, point contacts, bends and length, in that order. Use `native_plan_component_group` to preview an evenly spaced row or column. Apply the part moves and tidy the affected wires, then call the tool again for consistent reference and value label positions.

`native_check_layout` reports routes that touch a symbol outline, cross another pin lead or leave too little clearance as `wire_symbol_clearance`. `native_simplify_wiring` avoids these areas and allows a normal outward lead at the connected pin.

Use `native_plan_local_routing` when wires compete for the same space. Select 1 to 16 wires with `wire_ids` or `component_refs`. The tool keeps pins and junctions fixed and prefers more space between long parallel tracks. Use `apply: true` to apply the top result and check terminal groups. `native_check_layout` also suggests alignment moves for single-pin switches and indicators. Use `native_plan_local_placement` to preview the move and the resulting routes together.

Use `native_plan_local_placement` to compare placement and routing together when fixed pins force detours. Pass `movable_refs` and optionally `movable_junction_ids`. The result compares the best fixed routing with movable candidates and reports both local and whole-sheet metrics.

Use `native_preview_ordered_wiring` for facing pin pairs, for example `pairs: [[['K1','2'],['U1','1D']],[['K2','2'],['U1','2D']]]`. Reserve turning columns with `reserved_columns`. Use `supply_load_pins` to attach loads to an existing supply trunk in the same plan. Both previews return a `plan_id` for `native_apply_layout_plan`, which verifies terminal groups and layout in the same document and undoes failed edits. An absolute `image_prefix` and optional `region` create same-scale before/after images.

Use `native_plan_parallel_trunk` when the junctions and wires of a parallel supply branch need to move together. Pass `load_pins`, for example `{"R1": "1", "R2": "1"}`. The tool follows native connectivity to find a same-net, single-feed branch. Set `reuse_existing: true` to look for an existing trunk and attach the loads directly to it. Use `apply: true` to apply the plan and verify native terminal groups.

Use `native_compare_placements` to compare layouts of connected parts. Pass `candidates` such as `{"closer": {"U4": [0, -81]}, "spread": {"U4": [18, 0]}}`. Include current junction IDs to move them with the parts. The read-only tool compares pin approach, symbol clearance and routes, and reports unroutable wires. In `native_edit_batch`, use `move_component_preserving_wiring` and `move_junction` for the chosen moves. Check actual endpoints before applying `route_wire`.

For repeated branches between two facing rows of pins, pass `component_refs` alone to generate placements. Select both stages, the tap components and any series components that should move with them. `detected_lanes` lists the branches, `module_delta` compares crossings and bends, and `label_moves` suggests label positions. Export before and after images with the same `region` and `dpi`.

</details>

### Verify live F5 logic

Provide one input combination and expected indicator states per row to `native_verify_f5_cases`. See [F5 input](#f5-input). Use the same switch and indicator names throughout. The tool waits a specified simulated interval after switching inputs and takes one sample. That interval does not establish that the circuit is stable. A timeout stops the remaining cases. Uncertain indicator readings are marked `indeterminate`.

The supported parts are Multisim's built-in `INTERACTIVE_DIGITAL_CONSTANT` and `PROBE_DIG_RED`. The tool restores the switches and stops a run it started. Resume or stop an already-paused run first. For individual operations, use `native_control_interactive`, `native_set_logic_input`, and `native_read_logic_indicators`. These call Multisim's native events without moving the desktop pointer or typing keys.

<details>
<summary>Manual setup, circuit handoff, and regression tests</summary>

#### Manual installation

Install the matching [requirements](requirements/) lock in each Python environment, then install the gateway package. See the [manual commands](#manual-install). Copy [multisim.example.toml](multisim.example.toml) to `multisim.local.toml`, fill in absolute interpreter paths, and use `MULTISIM_NATIVE_INSTALL` under `[native.env]` for a custom Multisim directory. Point the client to the config with `multisim-unified-mcp --config`.

#### Hand a native document to COM

Use COM for a capability that needs it, a cross-check, or an explicit request. Pass the absolute path of the active `.ms14` that may be saved in place to `handoff_to_com`. The gateway checks the path, stops interactive simulation, saves, releases Native, connects COM, and opens the same file. On success it reports `saved_path` and `opened_path`. On failure, check `stage`, the confirmation fields, and `recovery`. A cancelled or timed-out step may have taken effect. Inspect the document and session before retrying. Disconnect COM before editing again.

Find voltage outputs with `com_enum_outputs` and use tools such as `com_run_transient` to measure them. See the [COM upstream install guidance](https://github.com/yxy050208/multisim-mcp/blob/v1.3.1/mcp_server/README.md#install) for optional XML conversion.

#### Verify saved logic cases

Call `com_verify_logic_cases` with saved `.ms14` cases whose inputs are held constant. See [COM input](#com-input). Each case uses a single transient run and compares the final sample at the same time across channels. Default TTL thresholds are ≤0.8 V for low and ≥2.0 V for high. In-between values fail. Set `duration_s` to cover propagation. Use this for combinational logic and validate timing separately. A custom COM server without synchronized multi-channel sampling can still verify one output per case.

#### Attach to the schematic editor

If several editors are open, use `native_attach` with the desired PID and document index. Inspect the project list with `native_list_projects`. Editor discovery skips `/SimServer` instances.

#### Regression test

[CI](.github/workflows/ci.yml) runs unit and MCP protocol tests without Multisim. The real regression uses temporary copies of user-supplied fixtures and requires an activated local installation. Close other Multisim editor windows and follow the [test commands and fixture guide](#tests).

</details>

## Multisim 14.3 compatibility

产品版本、安装包版本和可执行文件版本分别记录。通过安装器的文件版本检查后，仍需用 `--doctor` 核对运行时。COM 取决于 32 位 Automation API 的注册和授权。 / Product, package, and executable versions are tracked separately. Run `--doctor` after the installer version check. COM requires the 32-bit Automation API to be registered and available under your license.

| 环境 / Environment | 证据 / Evidence | 状态 / Status |
| --- | --- | --- |
| Patch 3，32 位 / x86，Education 安装包 / installer | 本项目实机验证，产品 / product `14.3.3.0`，NI 包 / package `14.3.3.49192`，`multisim.exe` 和 / and `MSInterface.dll` 文件 / file version `14.3.1500.0`。 | **已验证并支持 / Verified and supported**，Native、F5、COM、工程交接 / handoff |
| Patch 3，32 位 / x86，Professional | 外部项目实测 COM，报告相同的产品及文件版本。 / An independent project tested COM and reported the same product and file versions. | **仅有外部 COM 证据 / External COM evidence only**，本项目未验收 / unverified here。[External test report](https://github.com/egg-pikaq/multisim-agent#当前本机验证状态) |
| `14.3.0` | NI 核心包 / core package `14.3.0.49153-0+f1`，`multisim.exe` 文件版本 / file version `14.3.1482.0`。 | 安装器拒绝，Native 和 F5 指纹不匹配，COM 待实机验证。 / Rejected by the installer, Native and F5 fingerprints differ, COM untested here. |
| `14.3.1` | NI 核心包 / core package `14.3.1.49156-0+f4`，`multisim.exe` 文件版本 / file version `14.3.1480.0`。 | 安装器拒绝，Native 和 F5 指纹不匹配，COM 待实机验证。 / Rejected by the installer, Native and F5 fingerprints differ, COM untested here. |
| `14.3.2` | NI 核心包 / core package `14.3.2.49162-0+f10`，`multisim.exe` 文件版本 / file version `14.3.1482.0`。 | 安装器拒绝，Native 和 F5 指纹不匹配，COM 待实机验证。 / Rejected by the installer, Native and F5 fingerprints differ, COM untested here. |
| Native 模块或 F5 指纹不匹配 / Native or F5 fingerprint mismatch | Native 校验失败时拒绝启动或附加编辑器。基础指纹通过且仅 F5 指纹不匹配时，仍可使用基础 Native 功能。 / A base mismatch blocks Native launch and attachment. An F5-only mismatch blocks switch and indicator automation. | **对应功能不兼容 / Affected capability unsupported** |
| 64 位 Multisim 进程或只有 64 位 COM 注册 / 64-bit process or 64-bit-only COM registration | 当前 Native 配置针对 x86，COM 工作进程也是 32 位。 / The Native profile and COM worker target x86. | **不支持 / Unsupported** |

NI 的 Education 和 Professional 索引为四个版本分别列出相同的核心包 SHA-256。按 NI 索引验证并离线解包后，前三版与 Patch 3 的全部 15 项 Native 指纹及独立的 `interact.dll` 指纹均不匹配。四版 `MSInterface.dll` 中用于 COM 注册的资源逐字节相同，类型库的差异集中在 MIDL 编译信息。这为 COM 单独验证提供了依据。 / The NI Education and Professional feeds list the same core package checksum for each of the four versions. Offline extraction of checksum-verified packages showed that all 15 Native fingerprints and the separate `interact.dll` fingerprint differ from Patch 3 in the three earlier versions. The COM registration resource is identical across all four versions, and type library differences are confined to MIDL build metadata. This supports testing COM separately.

NI 资料 / NI sources · [Education package index](https://download.ni.com/support/nipkg/products/ni-c/ni-cds-educational/14.3/released/Packages) · [Professional package index](https://download.ni.com/support/nipkg/products/ni-c/ni-cds-professional/14.3/released/Packages) · [14.3 Readme](https://www.ni.com/pdf/manuals/circuit-design-suite-14.3.html) · [Patch 1](https://www.ni.com/en/support/documentation/supplemental/25/circuit-design-suite-14-3-patch-1-details.html) · [Patch 2](https://www.ni.com/en/support/documentation/supplemental/25/circuit-design-suite-14-3-patch-2-details.html) · [Patch 3](https://www.ni.com/en/support/documentation/supplemental/26/circuit-design-suite-14-3-patch-3-details.html) · [Automation API](https://www.ni.com/docs/en-US/bundle/multisim/page/topics/automation-api.html)

## Shared examples

### Install and diagnose

```powershell
.\install.ps1
.\.install\gateway\Scripts\multisim-unified-mcp.exe --config .install\multisim.local.toml --doctor
```

### Manual install

Run each command in its matching environment / 在对应环境运行。

```powershell
# 64-bit gateway
python -m pip install --no-deps --only-binary=:all: -r requirements/gateway.txt
python -m pip install --no-deps .
# 32-bit Native
python -m pip install --no-deps --only-binary=:all: -r requirements/native.txt
# 32-bit COM
python -m pip install --no-deps --only-binary=:all: -r requirements/com.txt
# All three / 三个环境均执行
python -m pip check
```

### Lab instruments and schematic setup

在完成网关安装后，从仓库根目录运行以下 PowerShell 命令。这里使用默认安装目录 `.install`。仪器配置需要 Node.js、编解码器和已保存的 `.ms14`。从网表生成原理图还需要本机模板包。

After installing the gateway, run these PowerShell commands from the repository root. They assume the default `.install` directory. Instrument configuration requires Node.js, the codec, and a saved `.ms14` design. Schematic generation from a netlist also requires a local component pack.

```powershell
$runtime = (Resolve-Path .\.install).Path
$codecRoot = Join-Path $runtime 'codec'
npm install --prefix $codecRoot --ignore-scripts --no-audit --no-fund electronics-workbench-decoder@0.2.0
$codec = Join-Path $codecRoot 'node_modules\electronics-workbench-decoder\dist'
$env:MULTISIM_MCP_EWD = Join-Path $codec 'ewd.js'
$env:MULTISIM_MCP_EWE = Join-Path $codec 'ewe.js'

# Optional for instrument-only use / 只配置仪器时可跳过此段
$comSource = Join-Path $runtime 'multisim-com-v1.3.1'
$componentPack = Join-Path $runtime 'component-pack'
git clone --depth 1 --branch v1.3.1 https://github.com/yxy050208/multisim-mcp.git $comSource
& (Join-Path $runtime 'com\Scripts\python.exe') (Join-Path $comSource 'tools\bootstrap_local_component_pack.py') --output $componentPack
```

把下面的设置加到已有 `multisim.local.toml` 的 `[com.env]` 段，保留已有设置。填写上一步对应的绝对路径，再重新连接 MCP。保存工程后用 `com_list_lab_instruments` 检查可用字段，向 `com_configure_lab_instrument` 提供新副本的输出路径。用 `native_capture_lab_panel` 可以截取当前打开的真实仪器面板。

Add the lines below to the existing `[com.env]` section of `multisim.local.toml`, using the absolute paths from the previous step. Retain the existing keys and reconnect the MCP client. Save the design before using `com_list_lab_instruments` to find available fields. Provide a new output path to `com_configure_lab_instrument`, then reopen that copy and use `native_capture_lab_panel` for a real instrument screenshot.

```toml
MULTISIM_MCP_EWD = 'C:\path\to\codec\dist\ewd.js'
MULTISIM_MCP_EWE = 'C:\path\to\codec\dist\ewe.js'
MULTISIM_MCP_TEMPLATE_DIR = 'C:\path\to\component-pack'
```

模板从已授权的本机 NI 样例生成并保留在本机。Generate the component pack from your licensed NI samples and keep it local.

### Native Grapher and multimeter

**Grapher 原生出图**

1. 用 `native_open_copy` 打开工程副本。用 `native_simulation_settings` 读取 `scope: "analysis"` 下的 `AC`、`TRAN` 或 `PSWEEP` 设置，再按返回的字段路径修改频率范围、每十倍频程点数、瞬态终止时间等。
2. 用 `native_configure_grapher_outputs` 列出并选择信号，例如 `["V(in)", "V(out)"]`。对于已保存扫描器件及其参数的 `PSWEEP`，可用 `native_configure_grapher_sweep_values` 替换扫描值，单位为 SI。
3. 用 `native_run_grapher` 运行并取得新结果页。传绝对 `.png` 路径就保存文件，省略路径就返回 MCP 图片。`native_export_grapher` 可再次截取当前页，无需重跑。PNG 来自 Multisim 原生窗口。当前支持中英文界面，并校验本机 Grapher 和分析模块指纹。

**XMM 万用表**

对已有 XMM 的保存工程，调用 `com_configure_lab_instrument` 把 `{"measurement_mode_code":2,"signal_mode_code":1,"show_panel":true}` 写入新副本。实机确认该组合打开 Ω/DC 面板。文件转换可在不启动 Multisim 时进行。com_decode_ms14_file 将绝对路径的 .ms14 解码为 XML，com_encode_ms14_file 从 XML 生成 .ms14。已有输出文件需显式设置 overwrite=true。修改 XML 后先在 Multisim 中打开副本检查。用 `native_open_copy` 打开该副本，再调用 `native_control_interactive` 的 `start`。用 `native_read_multimeter_panel` 取数值和单位，`ready: false` 表示显示还未更新。需要图时用 `native_capture_lab_panel`，测完调用 `stop`。

也可直接调用 `native_split_wire` 添加导线分叉接点，或调用 `native_configure_sheet_display` 设置原理图显示。空白图纸新放虚拟仪器、从空白预设选择扫描器件、切换 Grapher 历史结果页、设置坐标轴范围和游标仍需原生界面操作。

For native plots, open a working copy with `native_open_copy`. Read and update the saved analysis with `native_simulation_settings`, select signals with `native_configure_grapher_outputs`, and call `native_run_grapher`. If a parameter sweep already names a device and parameter, set its SI values with `native_configure_grapher_sweep_values`. The tools capture the real Grapher window as a PNG, inline or to an absolute path. Use `native_export_grapher` to recapture the selected result page.

For an existing XMM, save the settings above to a new copy with `com_configure_lab_instrument`. Reopen it, start interactive simulation, and read the live value with `native_read_multimeter_panel`. Capture the panel with `native_capture_lab_panel` if needed, then stop the simulation. Adding virtual instruments to a blank sheet, selecting a sweep device in a blank preset, switching result tabs, and controlling Grapher axes or cursors still require the editor interface.

### 正式实验模电仿真规划

依据《实验内容（模电部分）》的三个实验。以下是操作规划。

| 实验 | MCP 工作流 |
| --- | --- |
| 共源极放大器 | 用 `native_get_model` 读出 MOS_N 的本机模型名，用 `native_set_model_text` 保留模型名并设置 VTO、KP。先核对模型的 W/L 和讲义对 Kn 的定义。用 `native_run_analysis` 取工作点，必要时以 Rd 压降除以阻值求漏极电流。瞬态设置为 5 个周期并测 Vout 峰峰值。AC 按 1 Hz 至 100 MHz、decade、10 点／十倍频程及线性纵轴设置。用 `native_run_grapher` 得到原生图，随后用 `native_export_grapher(region=…)` 分别截取幅度和相位。用 `native_measure_lab_response` 取下限截止频率。 |
| 共源极输入、输出电阻 | 放置 VOLTMETER、AMMETER 的具体库型号和 DIPSW1。保存后用 `com_configure_ac_indicators` 写入交流模式。打开副本并启动交互仿真后，用 `native_set_lab_dip_switch` 控制负载。在接入和断开负载两个状态下分别等待稳定，再用 `native_read_schematic_meter` 读取表计，按讲义公式计算。需要用波形复核时，用 `native_read_lab_meter` 取稳定窗口的 AC RMS。 |
| 二阶巴特沃兹低通 | 配置 AC_VOLTAGE 的峰值、频率和独立 AC 幅值。瞬态按表格取 1、10、20、30、40 kHz 并测稳态峰峰值，正文只列到 30 kHz。按 1 Hz 至 100 kHz、decade、10 点／十倍频程及线性纵轴取得原生 AC 图。用 `native_measure_waveform` 的 `value_at`、`magnitude` 或 `phase_deg` 读指定游标位置，用 `native_measure_lab_response` 读转折点，再对改设为 10 kHz 的电容组合复查。 |
| RC 正弦波发生器 | 用 `native_configure_capacitor_initial_voltage` 把 C1 的初值设为 4 V。瞬态选 `IC=uic`，TSTOP 设为 0.01 s，讲义图给出 TMAX 为 10 µs。保留默认运放模型，用原生 Grapher 出图并测峰峰值和频率。修改选频网络后用同样方法验证 2 kHz。 |

需要原生游标图时，先运行 Grapher，再用 `native_set_grapher_cursors` 打开并在当前模拟曲线上定位两个游标。传入 `positions` 指定秒或 Hz。用 `native_export_grapher` 导出有标记的曲线，用 `native_export_grapher_cursor_table` 单独导出 Multisim 的游标表。需要结构化数值时，`native_read_waveform_cursors` 可从 RAW 读取两个位置的插值和坐标差。

在交互仿真中调用 `native_read_schematic_meter` 读取原理图上 stock VOLTMETER 或 AMMETER 的实际标签读数。返回量值为 V 或 A，同时带 AC/DC 模式。交流表在模拟时间推进后才会刷新，`ready: false` 表示等待期间没有得到原生更新。切换 DIPSW1 后要等电路稳定，再读取下一次更新。

共源极实验的 Vin 图中标为 1 mVpk，正文写 1 mV 峰峰值。两处单位定义不同，实际运行前要确认采用哪一个时域幅值。AC 小信号幅值按正文单独设为 1 mV。

### 后台实验与并行

长时间参数优化使用 `native_start_experiment` 提交后台任务，立即取得 ID。用 `native_experiment_status` 或 `native_list_experiments` 查看进度和结果；用 `native_cancel_experiment` 停止任务并等待参数恢复。失败的任务可用 `native_retry_experiment` 从保存的工程副本重试。

单项瞬态、AC 或工作点分析可用 `native_start_analysis` 启动，用 `native_analysis_status` 查询，用 `native_control_analysis` 暂停、恢复或停止。多阶段设计流程使用 `native_run_workflow`，并用 `native_workflow_status` 和 `native_control_workflow` 查询、取消或恢复。短分析仍可用同步工具 `native_run_analysis` 或 `native_run_parameter_sweep`。

一个 Native 工程会话同一时间只运行一个实验。后台实验运行时，状态查询和取消可继续处理；Native 与 COM 各自独立的工作可以并行，单个后端的工程操作仍按序保护。当前 Native 0.5.4 能保存实验记录，但服务重启后会将运行中的扫参任务标记为中断，检查记录后可手动重试。原生多阶段工作流保留阶段记录，支持从最近成功阶段恢复。它尚未具备 yxy 队列的自动重排队和崩溃隔离。

For long parameter sweeps, submit with `native_start_experiment` and keep its ID. Poll with `native_experiment_status` or `native_list_experiments`, cancel with `native_cancel_experiment`, and retry a failed run from its saved circuit copy with `native_retry_experiment`.

Start transient, AC, or operating point analyses with `native_start_analysis`, inspect them with `native_analysis_status`, and pause, resume, or stop with `native_control_analysis`. Use `native_run_workflow` for a multi-stage design task, with `native_workflow_status` and `native_control_workflow` for monitoring, cancellation, or resumption. Short synchronous calls remain available.

Each Native editor session runs one experiment at a time. Status and cancellation calls can proceed while it runs, and independent Native and COM work can run concurrently. Operations on the same backend remain serialized. Native 0.5.4 persists experiment records but marks active jobs interrupted after a service restart. Inspect and retry those records manually.

### Persistent job queue

用 `submit_job` 提交保存过的 `.ms14` 文件、工具名和工具参数。任务使用自己的输入快照与输出目录。用 `get_job`、`list_jobs`、`cancel_job` 或 `retry_job` 管理任务。网关恢复后会重新运行中断的任务，每次运行产生独立的产物目录。用 `MULTISIM_UNIFIED_JOB_DIR` 设置存储路径。

设置网关环境变量 `MULTISIM_UNIFIED_TOOL_PROFILE=daily` 可缩短工具发现列表，保留常用编辑、仿真和后台作业入口。

队列同时可处理一个 Native 作业和三个离线作业。Native Multisim 有单编辑器启动限制，先关闭正在使用的 Multisim 编辑器再提交 Native 后台作业。COM 参数、容差、温度、蒙特卡洛扫描和自动验收报告走 `com_submit_experiment_sweep` 或 `com_submit_circuit_experiment`，用 `com_get_experiment_job` 等工具管理。该 COM 队列由上游单 worker 调度。

离线队列支持 XML 解码、元件位置与参数修改、原理图美化、SPICE 导出和 ngspice 仿真。ngspice 需要本机可执行程序，可通过 `MULTISIM_MCP_NGSPICE` 配置。编解码需要 Node.js 和前述编解码器。需要自定义 ASCII 临时目录时设置 `MULTISIM_MCP_WORKDIR`。

On Linux, install the pinned COM Python package both in the Linux frontend and in a licensed Wine prefix with 32-bit Python. Use the Linux Python for `[com].command` and set `[com.env].MULTISIM_MCP_WORKER_PYTHON` to the absolute path to `tools/wine-com-worker.sh`. Set `MSIM_WINE_PREFIX`, `MSIM_WINE_PYTHON` and, if necessary, `MSIM_WINE_DISPLAY` in the same environment. Use Windows paths for direct COM project operations and local Linux paths for offline tools. This bridge requires a running Wine display. Native editor tooling remains a Windows backend.

### F5 input

```json
{
  "settle_time_s": 0.001,
  "cases": [
    {"name": "000", "inputs": {"A": 0, "B": 0, "Cin": 0}, "expected": {"S": 0, "Cout": 0}},
    {"name": "001", "inputs": {"A": 0, "B": 0, "Cin": 1}, "expected": {"S": 1, "Cout": 0}}
  ]
}
```

### COM input

```json
{
  "cases": [
    {"name": "000", "path": "ABSOLUTE_PATH_TO_ADDER_000.ms14",
     "expected": {"V(OutProbe)": 0, "V(OutProbe1)": 0}},
    {"name": "111", "path": "ABSOLUTE_PATH_TO_ADDER_111.ms14",
     "expected": {"V(OutProbe)": 1, "V(OutProbe1)": 1}}
  ]
}
```

### Tests

```powershell
python -m unittest discover -s tests -v
.\.install\gateway\Scripts\python.exe tests\smoke_multisim.py --config .install\multisim.local.toml --adder $adderFile --cases-dir $caseDirectory
```

| Fixture / 夹具 | Requirements / 要求 |
| --- | --- |
| `--adder` | Full adder / 全加器 `.ms14` with switches / 开关 `A`, `B`, `Cin`; indicators / 指示灯 `S`, `Cout`; outputs / 电压输出 `V(OutProbe)`, `V(OutProbe1)`; free reference / 空闲位号 `U3`. |
| `--cases-dir` | Eight saved input combinations / 八种已保存的输入组合. Use / 文件名为 `E5_000.ms14`–`E5_111.ms14`, with the same voltage outputs / 电压输出名相同. |
| `--analog` (optional / 可选) | A wired analog `.ms14` with a source and ground for checking layout, netlist, image export, and numerical analysis. 用带电源和地的模拟电路检查布局、网表、导图及数值分析。 |
