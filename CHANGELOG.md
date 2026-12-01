# 更新记录 · Changelog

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
