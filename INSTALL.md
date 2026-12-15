# 安装说明 · Installation

[简体中文](#简体中文) · [English](#english)

## Rust

发布包已含两种架构的扩展。直接下载源码可用 Python 回退。自行构建需 Rust MSVC 和 Visual Studio C++ Build Tools，在安装前执行以下命令。将路径换成本机对应的解释器。

The Windows release includes both extensions. Source checkouts use Python unless built with Rust MSVC and Visual Studio C++ Build Tools before installation.

```powershell
rustup target add i686-pc-windows-msvc
.\tools\build-geometry.ps1 -Python C:\Python312-32\python.exe -Destination src\multisim_unified_mcp
.\tools\build-geometry.ps1 -Python C:\Python313\python.exe -Destination src\multisim_unified_mcp
```

`MULTISIM_DISABLE_RUST=1` forces Python. `MULTISIM_REQUIRE_RUST=1` makes import failures explicit.

## 简体中文

需要 64 位 Windows、已激活的 32 位 NI Multisim 14.3.3 Patch 3（`multisim.exe` 文件版本 `14.3.1500.0`）、64 位 Python 3.11 或以上，以及 32 位 CPython 3.12。首次安装需要联网下载依赖。 [Python 下载](https://www.python.org/downloads/windows/) · [Multisim 兼容性](QUICKSTART.md#multisim-143-compatibility)

1. 在 GitHub 中下载 **Source code (zip)** 并解压。也可以用 Git 获取同一版本。 [GitHub ZIP](https://github.com/zixuanguo89/Multisim-MCP/archive/refs/heads/main.zip)

   ```powershell
   git clone https://github.com/zixuanguo89/multisim-mcp.git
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

## English

Install and activate 32-bit NI Multisim 14.3.3 Patch 3 on 64-bit Windows. The tested `multisim.exe` file version is `14.3.1500.0`. Install 64-bit Python 3.11 or later and 32-bit CPython 3.12. The first installation downloads dependencies. [Python downloads](https://www.python.org/downloads/windows/) · [Multisim compatibility](QUICKSTART.md#multisim-143-compatibility)

1. Download and extract **Source code (zip)** from GitHub ZIP, or get the same version with Git. [GitHub ZIP](https://github.com/zixuanguo89/Multisim-MCP/archive/refs/heads/main.zip)

   ```powershell
   git clone https://github.com/zixuanguo89/multisim-mcp.git
   Set-Location multisim-mcp
   ```

2. Open PowerShell in the directory containing `install.ps1`, install the gateway and backends, and run diagnostics.

   ```powershell
   .\install.ps1
   .\.install\gateway\Scripts\multisim-unified-mcp.exe --config .install\multisim.local.toml --doctor
   ```

   The default install directory is `.install`. If automatic Python discovery fails, use `py -0p` to list registered interpreters, then pass their full paths with `-Python64` and `-Python32`. For a custom Multisim installation, set `-MultisimPath` to the directory containing `multisim.exe`. A successful diagnostic reports `ok: true`.

3. **Connect Codex.** Copy the generated `[mcp_servers.multisim_unified]` block from `.install\multisim.client.toml` into `%USERPROFILE%\.codex\config.toml`, replacing the existing block with the same name if present. Reconnect MCP or restart the client, then call `gateway_status` and check that both Native and COM report `reachable: true`. For another stdio client, use the generated `command` and `args`.

Offline `.ms14` conversion, instrument settings, and schematic generation from netlists require the Node.js codec setup. Schematic generation also needs a component pack from your licensed local Multisim samples. For offline simulation, set `MULTISIM_MCP_NGSPICE` in the `[com.env]` section of `multisim.local.toml` to the ngspice executable. [Instrument and schematic setup](QUICKSTART.md#lab-instruments-and-schematic-setup) · [Offline jobs and ngspice](QUICKSTART.md#persistent-job-queue)
