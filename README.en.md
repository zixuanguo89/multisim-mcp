# Multisim MCP Lab Edition

[简体中文](README.md) · **English**

An unofficial local MCP integration for NI Multisim, focused on helping AI assistants produce clean, readable schematic wiring. It supports native project editing, interactive simulation, and numerical analysis.

This fork builds on [Arthyra/multisim-mcp v0.8.0](https://github.com/Arthyra/multisim-mcp/tree/v0.8.0) and adds DC sweep, waveform measurements, and instrument tools for analog electronics labs. See the [changelog](CHANGELOG.md) for release details and hardware verification.

[Installation](#installation) · [Quick start](QUICKSTART.md#english)

## Installation

Install and activate 32-bit NI Multisim 14.3.3 Patch 3 on 64-bit Windows. The tested `multisim.exe` file version is `14.3.1500.0`. Install 64-bit Python 3.11 or later and 32-bit CPython 3.12. The first installation downloads dependencies. [Python downloads](https://www.python.org/downloads/windows/) · [Multisim compatibility](QUICKSTART.md#multisim-143-compatibility)

1. Download and extract **Source code (zip)** from GitHub Releases, or get the same version with Git. [GitHub Releases](https://github.com/zixuanguo89/multisim-mcp/releases)

   ```powershell
   git clone --branch v0.8.2-lab.1 https://github.com/zixuanguo89/multisim-mcp.git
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

## Schematic routing

- **Plan placement from pin connections.** Whole-sheet planning can infer component groups from native connectivity or use groups and locked positions you specify. It compares placements and routing corridors to reduce bends, crossings, and tight parallel runs.
- **Share a trunk within a net.** New wires and native branch junctions can be created in one edit. For existing circuits, local rerouting can include neighboring wires that cross, overlap, or run too close for long stretches.
- **Preview and verify the edit.** Compare candidates on one working copy, then verify pin-to-net assignments and check for collisions after applying a plan. Export before-and-after images at the same scale when needed. See [schematic layout and routing](QUICKSTART.md#schematic-layout-and-routing).

## Native editing and simulation

- **Edit schematics.** Look up and place specific parts from the Multisim master database, save an editable `.ms14`, and verify electrical connectivity using the native netlist.
- **Check a digital truth table.** Run interactive simulation in Multisim (press F5 to start it manually), set each switch combination, and compare live indicators with expected values after a specified simulated interval. The tool then restores the original switches.
- **Measure voltages and read waveforms.** Use Native first for DC operating-point, DC sweep, transient, and AC analysis. Hand the saved circuit to COM for a COM-specific capability, a cross-check, or an explicit request. The gateway verifies that both backends use the same file.

## Analog lab tools

- `native_run_dc_sweep` sweeps an independent source in the native simulator. `native_start_experiment` submits a background parameter sweep with status, cancellation, listing, and retry tools. Independent Native and COM tasks can run concurrently. A single editor session stays serialized and accepts one active experiment. Interrupted records require manual inspection and retry after service restart. See [Background experiments and concurrency](QUICKSTART.md#后台实验与并行).
- `native_measure_lab_response` measures cutoff frequencies, bandwidth, and 10–90% rise or fall time. `native_read_lab_meter` reads DC and RMS results from waveforms, and `native_export_lab_plot` renders traces and Bode plots.
- `native_run_grapher` runs the saved AC, transient, or parameter sweep and captures the native result page. `native_export_grapher` captures the selected page again. Select traces with `native_configure_grapher_outputs`. See [Native Grapher and multimeter](QUICKSTART.md#native-grapher-and-multimeter).
- `com_list_lab_instruments` and `com_configure_lab_instrument` read saved instrument settings or apply them to a new `.ms14` copy. After reopening, use `native_capture_lab_panel` to capture an open panel or `native_read_multimeter_panel` to get an XMM value and unit. See the [local setup](QUICKSTART.md#lab-instruments-and-schematic-setup).

## Compatibility and limits

- Real tests verified 32-bit NI Multisim `14.3.3.0` on 64-bit Windows, with `multisim.exe` file version `14.3.1500.0`. The installer checks the file version. Native verifies the fingerprints of key modules before use. See the [compatibility matrix](QUICKSTART.md#multisim-143-compatibility) for patch and edition coverage.
- Automatic switch and indicator operations support `INTERACTIVE_DIGITAL_CONSTANT` and `PROBE_DIG_RED`. Truth-table rows are sampled after a fixed simulated interval. Verify timing behavior separately.
- The routing planner compares a finite set of candidates. Review the result on a working copy, paying particular attention to feedback loops, power rails, and manually routed areas.
- COM numerical analysis uses the Windows automation interface. Logic checks on saved COM cases are intended for combinational circuits with held inputs. Native and COM run in separate processes behind one stdio MCP connection.

## Documentation and upstream projects

[Quick start](QUICKSTART.md#english) covers diagnostics, examples, and verification. [AGENTS.md](AGENTS.md) covers circuit checks and protecting the original design.

DeepSeek Harness can connect to the local gateway through the adapter in this repository. See the [Harness adapter setup](integrations/deepseek-harness/README.md#english).

[Multisim Native MCP v0.5.4](https://github.com/y-wi/multisim-native-mcp/tree/v0.5.4) provides native editing, checks, and simulation. [Multisim MCP v1.3.1](https://github.com/yxy050208/multisim-mcp/tree/v1.3.1) provides COM numerical analysis. This project adds whole-sheet layout and routing, row-by-row interactive truth-table checks, and a same-file handoff.

## License

The gateway uses the [MIT license](LICENSE). Users install and activate their own copy of Multisim. See the [third-party notices](THIRD_PARTY_NOTICES.md) for Frida, non-public interfaces, and upstream dependencies.
