# 更新记录 · Changelog

## v0.8.2-lab.1

- 支持原生 Grapher 游标定位和游标表导出，以及读取交互仿真中的原理图表计。保存交流表模式时保留多行 SPICE 模板。

- 网关可选择 Grapher 输出、更新已保存的器件扫描值、运行原生 AC／瞬态／参数扫描，并取得原生结果页 PNG。开放导线分叉、图纸显示与分析设置。
- 支持配置现有 XMM 的保存设置并读取真实万用表面板。实机验证覆盖每十倍频程 10／100／1000 点的四电容扫描、600 µs 的 RLC 瞬态及电阻扫描、223 Ω 的万用表读数。
- Run saved AC, transient, and parameter sweeps in Grapher, select traces, and capture native PNGs. The gateway also exposes wire splitting, sheet display, and analysis settings.
- Configure existing XMM instruments and read the live panel. Real Multisim checks covered four capacitances at 10, 100, and 1000 points per decade, a 600 µs RLC transient and resistance sweep, and a 223 Ω meter reading.
- 开放 Native 后台分析、参数实验及可恢复多阶段工作流。状态、取消、重试和恢复接口已接通。Native 与 COM 独立任务可并行，运行中的任务可继续查询和控制。
- Add offline .ms14-to-XML decoding and XML-to-.ms14 encoding with absolute-path and overwrite guards.
- Expose Native background experiment submission, listing, status, cancellation, and retry. Native and COM sessions are independently serialized, so unrelated work can proceed concurrently and an active experiment can still be monitored or cancelled.
- 新增隔离作业队列。网关重启后自动重新排队未完成作业，同机支持一个 Native 作业与三个离线作业并行。开放 COM 持久实验队列，以及参数、容差、温度和蒙特卡洛扫描。
- 加入中文路径桥接、离线工程编辑、美化、SPICE 导出和 ngspice 仿真。安装器默认使用 Native 0.5.4，另提供 Linux/Wine COM 桥接。Wine 桥接尚未实机验收。
- Durable jobs recover on gateway restart and can run one Native job alongside three offline jobs. The COM gateway exposes durable experiment and sweep submission, including parameter, tolerance, temperature, and Monte Carlo modes.
- Offline tools cover Unicode paths, schematic editing and beautification, SPICE export, and ngspice. The installer pins Native 0.5.4. Linux/Wine COM bridge support is experimental.

## v0.8.1-lab.1

模电实验预发布版，基于 [Arthyra/multisim-mcp v0.8.0](https://github.com/Arthyra/multisim-mcp/tree/v0.8.0)。Python 包版本为 `0.8.1a1`。

- 新增 Native DC Sweep、参数扫描、波特图和波形导出，以及截止频率、带宽、上升／下降时间和 RMS 测量。
- 支持保存函数发生器和示波器设置到新的 `.ms14` 副本，截取已打开的真实仪器面板，并通过 COM 同步采集多个瞬态通道。
- 开放直接改值、替换、撤销／重做和切换图纸。修正字面量表达式更新后的有效参数值回读。
- 开放由网表生成可编辑原理图，支持从本机授权样例安装基础模板包。[安装说明](QUICKSTART.md#lab-instruments-and-schematic-setup)

实机验证使用 64 位 Windows 上的 32 位 Multisim 14.3.3.0（`multisim.exe` 文件版本 `14.3.1500.0`）。CMOS 反相器 DC Sweep 得到 21 点，RC 瞬态测得 10–90% 上升时间约 219.7 µs。实测还覆盖波特图、参数恢复、COM 双通道同步、真实示波器截图，以及函数发生器设定在 native 网表中的回读。

仪器参数经工程副本生效。真实万用表面板尚未实测。基础模板包之外，`CD4017`、`DFF8`、`SWB`、`TIMER8` 需要另行准备兼容模板。

### English

Analog lab preview based on [Arthyra/multisim-mcp v0.8.0](https://github.com/Arthyra/multisim-mcp/tree/v0.8.0), with Python distribution version `0.8.1a1`.

- Native DC sweep and parameter sweep, waveform and Bode plots, cutoff and bandwidth measurements, 10–90% edge timing, and RMS measurements.
- Saved generator and oscilloscope settings, live instrument screenshots, and synchronized multi-channel COM transient acquisition.
- Direct parameter editing, component replacement, undo and redo, sheet selection, and corrected parameter readback for literal expressions.
- Editable schematics from SPICE netlists with a user-generated local component pack. [Setup guide](QUICKSTART.md#lab-instruments-and-schematic-setup)

Hardware checks used 32-bit Multisim 14.3.3.0 on 64-bit Windows and verified a 21-point CMOS inverter sweep, a 219.7 µs RC rise time, parameter restoration, Bode plots, synchronized COM acquisition, and the oscilloscope panel.

Instrument settings take effect after reopening the resulting design copy. The physical multimeter panel has yet to be verified. The four extended template families listed above require separate local templates.
