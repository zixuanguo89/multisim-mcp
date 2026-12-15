"""Launch the pinned native backend with editor-only process discovery."""

from __future__ import annotations

from base64 import b64encode
from bisect import bisect_left
from functools import cache
from hashlib import sha256
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory, mkdtemp
from time import monotonic, sleep
from typing import Literal
from uuid import uuid4

from mcp.types import CallToolResult, ImageContent
from pydantic import StrictInt


NATIVE_VERSIONS = ("0.5.2", "0.5.4")
INTERACT_SHA256 = "68a99100ed189486f72fbe06c9aa92ab21b20f8ce0d72d3c51b9aa2093fca3f6"
SIM_SERVER = re.compile(r'(?:^|\s)"?/simserver(?=[:\s"]|$)', re.IGNORECASE)


@cache
def require_grapher_profile(install):
    fingerprints = {
        "grapher.dll": "9050ae732b920a6189dc4304ec27151cc75d2ea1b67e65ae82b92f95246b1b0e",
        "asys.dll": "d1230b1e840e96ab76bf1be31881f4e55e658d7c2bfc13076655fc15d242dcf3",
    }
    for name, digest in fingerprints.items():
        path = Path(install) / name
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Native Grapher requires the verified Multisim 14.3.1500.0 {name}")


def open_with_output(open_document, output_path, managed_copies):
    """Give omitted outputs an isolated location outside the user's project."""
    if output_path:
        return open_document(output_path)
    path = Path(mkdtemp(prefix="multisim-mcp-")).resolve() / "working.ms14"
    try:
        result = open_document(str(path))
    except Exception:
        if not path.exists() and not any(path.parent.iterdir()):
            path.parent.rmdir()
        raise
    managed_copies.add(path)
    return {**result, "temporary_working_copy": str(path)}


def discard_managed_copy(path, managed_copies):
    """Remove only the implicit working file and its directory if empty."""
    if path not in managed_copies:
        return False
    path.unlink(missing_ok=True)
    managed_copies.remove(path)
    if not any(path.parent.iterdir()):
        path.parent.rmdir()
    return True


def export_schematic_image(export_image, output_path, overwrite, dpi, scale, region,
                           fit_content, padding, show_frame, show_grid):
    """Use the native exporter for both file export and transient MCP previews."""
    if fit_content is None:
        fit_content = output_path is None and region is None
    options = (overwrite, dpi, scale, region, fit_content, padding, show_frame, show_grid)
    if output_path is not None:
        return export_image(output_path, *options)


    with TemporaryDirectory(prefix="multisim-mcp-preview-") as directory:
        png = Path(directory) / "schematic.png"
        metadata = export_image(str(png), *options)
        data = b64encode(png.read_bytes()).decode("ascii")
    return CallToolResult(
        content=[ImageContent(type="image", mime_type="image/png", data=data)],
        structured_content={key: value for key, value in metadata.items() if key != "path"},
    )


def reuse_editor_views(script):
    """Make the pinned agent reuse views for single-sheet schematics."""
    activate = "'mscdecl')(treeInstance(),0,1);"
    if script.count(activate) != 1:
        raise RuntimeError("The pinned native editor's sheet activation code has changed")
    # The native reuse flag worked on single-sheet projects. During multi-sheet
    # save verification it can crash the editor, so keep that workflow unchanged.
    return script.replace(activate, "'mscdecl')(treeInstance(),"
                          "diagram().candidates.filter(s=>/CSCH_CAPSubSheet/.test(s.name)).length===1?1:0,1);")


def multisim_processes() -> dict[int, tuple[str | None, str | None]]:
    import pythoncom
    from win32com.client import GetObject

    pythoncom.CoInitialize()
    try:
        rows = GetObject("winmgmts:").ExecQuery(
            "SELECT ProcessId, CommandLine, ExecutablePath FROM Win32_Process WHERE Name='multisim.exe'"
        )
        try:
            return {row.ProcessId: (row.CommandLine, row.ExecutablePath) for row in rows}
        finally:
            del rows
    finally:
        pythoncom.CoUninitialize()


class EditorDevice:
    def __init__(self, device):
        self.device = device

    def enumerate_processes(self):
        excluded = {pid for pid, (command, _) in multisim_processes().items() if SIM_SERVER.search(command or "")}
        return [process for process in self.device.enumerate_processes() if process.pid not in excluded]


def require_native_profile(runtime_status):
    status = runtime_status()
    if not (status["available"] and status["compatible"]):
        raise RuntimeError("Native requires the verified Multisim 14.3.1500.0 module fingerprints")


def distant_power_labels(components, wires, page, intersects):
    """Warn about power labels more than three eighths of an inch from their symbols."""
    issues = []
    segments = [(a, b) for wire in wires for a, b in zip(wire["points"], wire["points"][1:])]
    for part in components:
        if not part.get("power_symbol"):
            continue
        body = part["body_bounds"]
        for label in part["labels"]:
            if not label["text"] or not label.get("bounds"):
                continue
            box = label["bounds"]
            dx = max(body["left"] - box["right"], box["left"] - body["right"], 0)
            dy = max(body["top"] - box["bottom"], box["top"] - body["bottom"], 0)
            if dx * dx + dy * dy <= 36 * 36:
                continue

            issue = {"kind": "distant_power_label", "severity": "warning", "component": part["ref"],
                     "label_kind": label["kind"], "label_id": label["id"], "label_text": label["text"],
                     "distance": round((dx * dx + dy * dy) ** .5, 1),
                     "message": "The power label is far from its symbol (distance in sheet units)."}
            obstacles = [p["body_bounds"] for p in components]
            obstacles += [l["bounds"] for p in components for l in p.get("labels", ())
                          if l["id"] != label["id"] and l["text"] and l.get("bounds")]
            half_width = (box["right"] - box["left"]) / 2
            half_height = (box["bottom"] - box["top"]) / 2
            mid_x = (body["left"] + body["right"]) / 2
            mid_y = (body["top"] + body["bottom"]) / 2
            candidates = ((body["right"] + 6 + half_width, mid_y), (body["left"] - 6 - half_width, mid_y),
                          (mid_x, body["bottom"] + 6 + half_height), (mid_x, body["top"] - 6 - half_height))
            for x, y in candidates:
                x, y = round(x), round(y)
                bounds = {"left": x - half_width, "right": x + half_width,
                          "top": y - half_height, "bottom": y + half_height}
                if not (page["left"] <= bounds["left"] <= bounds["right"] <= page["right"] and
                        page["top"] <= bounds["top"] <= bounds["bottom"] <= page["bottom"]):
                    continue
                if any(max(r["left"], bounds["left"]) < min(r["right"], bounds["right"]) and
                       max(r["top"], bounds["top"]) < min(r["bottom"], bounds["bottom"]) for r in obstacles):
                    continue
                if any(intersects(a, b, bounds) for a, b in segments):
                    continue
                issue["suggestion"] = "move_component_label"
                issue["suggested_arguments"] = {"component_ref": part["id"], "kind": label["kind"], "x": x, "y": y}
                break
            issues.append(issue)
    return issues


def missing_global_supplies(components, netlist_statements, diagnostics):
    """Report global rail names found on hidden pins but absent outside logic bridges."""
    rails = {"VCC", "GND", "VDD", "VSS", "VEE"}
    already_reported = {d.get("node", "").upper() for d in diagnostics}
    circuit_nodes = set()
    for statement in netlist_statements:
        body = [token.upper() for token in statement[1:]]
        if (statement[0].upper().startswith("X") and
                any(re.match(r"(?:TTL|CMOS)\w*(?:RCV|DRV)(?:_|$)", token) for token in body)):
            continue
        circuit_nodes.update(body)

    missing = {}
    for part in components:
        for pin in part.get("hidden_power_pins", ()):
            node = (pin["net"] or "").upper()
            if node in rails and node not in circuit_nodes and node not in already_reported:
                missing.setdefault(node, []).append({"ref": part["ref"], "pin": pin["number"], "name": pin["name"]})
    return [{"kind": "hidden_power_rail", "severity": "warning", "node": node, "components": parts,
             "reason": "missing_connection", "suggestion": "connect_hidden_power_rail",
             "message": f"Hidden power pins use {node}, but it has no external connection in the native netlist."}
            for node, parts in sorted(missing.items())]


def render_bitmap(call, operation, args):
    region = args["region"]
    left, top, right, bottom = (region[key] for key in ("left", "top", "right", "bottom"))
    if not (left or top) or right <= 0 or bottom <= 0:
        return call(operation, args)
    bounds = call("circuitState")["content_bounds"]
    if bounds and ((left < 0 and bounds["left"] < 0) or (top < 0 and bounds["top"] < 0)):
        # Retain the upstream renderer for real objects left of or above the sheet origin.
        return call(operation, args)

    # Moving the drawing root for a crop leaves interactive switch faces behind.
    # Render at the original origin and crop the actual native pixels instead.
    origin_region = {**region, "left": 0, "top": 0}
    result = call(operation, {**args, "region": origin_region})
    if operation == "exportInteractiveImage" and not result["ready"]:
        return result

    from PIL import Image

    factor = args["render_scale"]
    width, height = round((right - left) * factor), round((bottom - top) * factor)
    offset_x, offset_y = round(left * factor), round(top * factor)
    path = Path(args["path"])
    with Image.open(path) as bitmap:
        cropped = Image.new("RGB", (width, height), "white")
        if bounds and not args["show_frame"] and not args["show_grid"]:
            # The renderer may still draw coordinate rulers with the frame disabled.
            # Preserve content, including its antialiased edge, on a clean canvas.
            x0 = max(0, round((bounds["left"] - 6) * factor))
            y0 = max(0, round((bounds["top"] - 6) * factor))
            x1 = min(bitmap.width, round((bounds["right"] + 6) * factor))
            y1 = min(bitmap.height, round((bounds["bottom"] + 6) * factor))
            if x1 > x0 and y1 > y0:
                cropped.paste(bitmap.crop((x0, y0, x1, y1)), (x0 - offset_x, y0 - offset_y))
        elif bounds or args["show_frame"] or args["show_grid"]:
            cropped.paste(bitmap, (-offset_x, -offset_y))
    cropped.save(path, format="BMP")
    return {**result, "region": region, "width": width, "height": height}


class EditorFrida:
    def __init__(self, frida, install, runtime_status):
        self.frida = frida
        self.executable = (install / "multisim.exe").resolve()
        self.runtime_status = runtime_status

    def get_local_device(self):
        return EditorDevice(self.frida.get_local_device())

    def attach(self, pid):
        _, image = multisim_processes().get(pid, (None, None))
        if not image or Path(image).resolve() != self.executable:
            raise RuntimeError("Native cannot verify that the selected process uses the configured Multisim executable")
        require_native_profile(self.runtime_status)
        return self.frida.attach(pid)

    def __getattr__(self, name):
        return getattr(self.frida, name)


def main() -> None:
    import frida
    from multisim_native_mcp import __version__
    from multisim_native_mcp import bridge, server, service
    from multisim_unified_mcp.layout_workflow import (
        apply_reviewed_layout, layout_identity, placement_operations, register_layout_plan,
    )
    from multisim_unified_mcp.lab_analysis import (
        bandwidth, edge_time, parameter_readback, response_vectors, waveform_plot,
    )
    from multisim_unified_mcp.lab_panels import capture_panel, read_multimeter_panel
    from multisim_unified_mcp.lab_grapher import (
        grapher_cursor_readout, grapher_image, grapher_outputs, position_grapher_cursors,
        run_saved_grapher, set_grapher_cursors,
    )
    from multisim_native_mcp.measurements import series
    from multisim_native_mcp.waveforms import export_csv, parse_raw, signal_index, summarize
    from mcp.types import CallToolResult, ImageContent

    layout_plans = {}
    managed_copies = set()

    if __version__ not in NATIVE_VERSIONS:
        raise RuntimeError(f"The native worker requires multisim-native-mcp {NATIVE_VERSIONS}")

    upstream_status = server.host.runtime_status

    def runtime_status():
        return {**upstream_status(), "profile_enforced": True}

    server.host.runtime_status = runtime_status
    # Both upstream attachment paths use this guard before loading private code.
    bridge.frida = service.frida = EditorFrida(frida, bridge.INSTALL, runtime_status)

    upstream_call = server.host.call

    def call_editor(operation, args=None):
        if operation in ("exportImage", "exportInteractiveImage") and args and args.get("region"):
            return render_bitmap(upstream_call, operation, args)
        return upstream_call(operation, args)

    server.host.call = call_editor

    upstream_open = bridge.NativeHost._open

    def open_editor(host, source_path, isolated=False, output_path=None, _startup_attempt=0):
        require_native_profile(runtime_status)
        try:
            return upstream_open(host, source_path, isolated, output_path, _startup_attempt)
        except RuntimeError as error:
            # On some cold launches the x86 Frida agent exits before the
            # circuit is editable. Retry only the creation of an owned editor.
            if isolated or _startup_attempt or str(error) != "Multisim exited during startup with code 3221225477":
                raise
            return upstream_open(host, source_path, _startup_attempt=1)

    bridge.NativeHost._open = open_editor

    upstream_create = server.host.create

    def create_editor(title="Circuit", output_path=None):
        require_native_profile(runtime_status)
        return upstream_create(title, output_path)

    server.host.create = create_editor

    upstream_script = bridge.editor_script
    logic_script = Path(__file__).with_name("interactive_logic.js").read_text(encoding="utf-8")
    diagnostics_script = Path(__file__).with_name("schematic_diagnostics.js").read_text(encoding="utf-8")
    grapher_script = Path(__file__).with_name("lab_grapher.js").read_text(encoding="utf-8")

    def editor_script():
        logic_profile_matches.cache_clear()
        source = reuse_editor_views(upstream_script())
        label_function = "function straightenComponentLabels(ref) {"
        if source.count(label_function) != 1:
            raise RuntimeError("The pinned native editor's label orientation code has changed")
        source = source.replace(label_function, label_function + "\n  uprightReflections(ref);")
        return "\n".join((source, logic_script, diagnostics_script, grapher_script))

    bridge.editor_script = service.editor_script = editor_script
    from multisim_native_mcp import edit_contracts

    service.MUTATIONS.update(("uprightLabels", "moveForPlacement"))
    edit_contracts.OPERATIONS["move_component_preserving_wiring"] = "moveForPlacement"
    edit_contracts.COMPONENT_OPERATIONS.add("moveForPlacement")

    def power_netlist(include_parameters=False):
        from multisim_native_mcp.netlist_diagnostics import statements

        result = server.host.netlist()
        state = server.host.call("circuitStateWithPower", {"include_parameters": include_parameters})
        if not result.get("failed"):
            result["diagnostics"].extend(missing_global_supplies(
                state["components"], statements(result["content"]), result["diagnostics"],
            ))
        return result, state

    for name in ("native_get_parameters", "native_set_parameter", "native_edit_batch"):
        server.server.remove_tool(name)

    @server.server.tool()
    @server.checked
    def native_get_parameters(component_ref: str) -> dict:
        """Read numeric and expression parameters. A resolved literal is returned as value; stored_value identifies a different native slot."""
        return parameter_readback(server.native_get_parameters(component_ref))

    @server.server.tool()
    @server.checked
    def native_set_parameter(component_ref: str, index: int, value: float | None = None,
                             expression: str | None = None) -> dict:
        """Set an existing parameter by index or literal expression, then read back the effective value. Use native_get_parameters to find the index."""
        return parameter_readback(server.native_set_parameter(component_ref, index, value, expression))

    @server.server.tool()
    @server.checked
    def native_configure_capacitor_initial_voltage(component_ref: str, voltage_v: float | None) -> dict:
        """Set IC on a stock CAPACITOR_VIRTUAL. Null disables it. Use user-defined transient initial conditions."""
        if voltage_v is not None and not math.isfinite(voltage_v):
            raise ValueError("Initial voltage must be finite")
        with server.host.lock:
            if server.native_get_parameters(component_ref)["info"][1] != "CAPACITOR_VIRTUAL":
                raise ValueError("The initial-voltage slots are verified for CAPACITOR_VIRTUAL")
            operations = [
                {"operation": "set_parameter", "arguments": {
                    "component_ref": component_ref, "index": index, "expression": str(value),
                }}
                for index, value in ((4, int(voltage_v is not None)), (5, voltage_v or 0.0))
            ]
            return parameter_readback(server.native_edit_batch(operations, True, True, True))

    @server.server.tool()
    @server.checked
    def native_edit_batch(operations: list[dict], include_state: bool = True,
                          atomic: bool = True, include_parameters: bool = False) -> dict:
        """Apply edits as one undo unit. Use standalone edit names (with or without native_) and their argument names. Atomic batches roll back on failure. Returns effective literal parameter values."""
        return parameter_readback(server.native_edit_batch(operations, include_state, atomic, include_parameters))

    if __version__ == "0.5.4":
        server.server.remove_tool("native_run_dc_sweep")

    @server.server.tool()
    @server.checked
    def native_run_dc_sweep(source_ref: str, start: float, stop: float, step: float) -> dict:
        """Sweep a named independent voltage or current source in Multisim's native SPICE engine. The source value and stored analysis settings are preserved. Returns RAW, CSV and numerical series metadata."""
        if not re.fullmatch(r"[VI][A-Za-z0-9_]+", source_ref, re.IGNORECASE):
            raise ValueError("source_ref must be an independent source reference such as V1 or I1")
        if not all(map(math.isfinite, (start, stop, step))) or start == stop or not step:
            raise ValueError("Use finite start and stop values and a nonzero step")
        steps = (stop - start) / step
        if not 1 <= steps <= 9999:
            raise ValueError("Step must traverse the requested range in 1 to 9999 increments")
        host = server.host
        with host.lock:
            if host.interactive_status()["state_name"] in ("running", "paused"):
                raise ValueError("Stop interactive simulation before running DC Sweep")
            report, _ = power_netlist()
            if report["failed"] or any(d.get("reason") == "missing_connection" for d in report["diagnostics"]):
                raise ValueError("Resolve the native netlist errors or missing supplies before sweeping")
            sources = {line.split()[0].casefold(): line.split()[0]
                       for line in report["content"].splitlines() if re.match(r"^[vi]\S+\s", line, re.I)}
            source = sources.get((source_ref[0] + source_ref).casefold()) or sources.get(source_ref.casefold())
            if source is None:
                raise ValueError(f"Source {source_ref} was not found in the native netlist")
            command = f"dc {source} {start:.16g} {stop:.16g} {step:.16g}"
            stem = host.folder() / ("dc-sweep-" + uuid4().hex)
            host.analysis_started.clear()
            try:
                host.numeric_session_used = True
                with host.analysis_transport(stem) as transport:
                    result = host.call("simulate", {
                        "source_path": str(transport.with_suffix(".cir")),
                        "saved_commands": {"command": command, "options_command": ""},
                    })
                    if result.get("failed"):
                        raise RuntimeError("Multisim DC Sweep failed: " + str(result.get("errors") or result.get("error_text")))
                    host.call("simulationExport", {"path": str(transport.with_suffix(".raw"))})
            finally:
                host.analysis_started.clear()
            raw, csv = stem.with_suffix(".raw"), stem.with_suffix(".csv")
            data = parse_raw(raw)
            if not re.search(r"dc\s+(?:transfer|sweep)", data["plot"] or "", re.IGNORECASE):
                raise RuntimeError(f"Multisim returned an unexpected plot: {data['plot']}")
            export_csv(data, csv)
            return {"analysis": "dc_sweep", "source_ref": source_ref, "command": command,
                    "plot": data["plot"], "points": data["points"], "vectors": summarize(data),
                    "raw_path": str(raw), "csv_path": str(csv), "unit_system": "SI"}

    def measured_series(raw_path, signal, reference, start, stop):
        data = parse_raw(Path(raw_path))
        if not data["complex"] and data["rows"][-1][0] < data["rows"][0][0]:
            data = {**data, "rows": list(reversed(data["rows"]))}
        axis, samples = series(data, signal, start, stop)
        if reference is not None:
            _, reference_samples = series(data, reference, start, stop)
        else:
            reference_samples = [1.0] * len(samples)
        return data, axis, samples, reference_samples

    @server.server.tool()
    @server.checked
    def native_measure_lab_response(raw_path: str, signal: str,
                                    kind: Literal["bode", "rise", "fall"] = "bode",
                                    reference: str | None = None, start: float | None = None,
                                    stop: float | None = None, drop_db: float = 3.0,
                                    initial: float | None = None, final: float | None = None) -> dict:
        """Measure peak-relative AC cutoffs and bandwidth, or a transient 10–90% rise/fall time. For AC pass the input as reference. Null cutoffs were not bracketed by the sampled sweep."""
        data, axis, samples, reference_samples = measured_series(raw_path, signal, reference, start, stop)
        if kind == "bode" and data["complex"]:
            gains, _ = response_vectors(axis, samples, reference_samples)
            return {"signal": signal, "reference": reference, **bandwidth(axis, gains, drop_db)}
        if kind != "bode" and not data["complex"] and data["variables"][0]["kind"] == "time":
            if reference is not None:
                raise ValueError("An edge is measured on one signal; pass initial and final levels if needed")
            return {"signal": signal, **edge_time(axis, samples, kind, initial, final)}
        raise ValueError("Bode measurements require AC data and edge measurements require transient data")

    @server.server.tool()
    @server.checked
    def native_read_lab_meter(raw_path: str, signal: str, reference: str | None = None,
                              start: float | None = None, stop: float | None = None) -> dict:
        """Measure DC mean, AC RMS, true RMS, min/max and peak-to-peak from a simulated voltage or current waveform. An optional reference is subtracted sample by sample."""
        data, axis, samples, reference_samples = measured_series(raw_path, signal, reference, start, stop)
        variable = data["variables"][signal_index(data, signal)]
        if data["complex"] or variable["kind"] not in ("voltage", "current"):
            raise ValueError("Meter readings require a real voltage or current signal")
        if len(data["rows"]) > 1 and data["variables"][0]["kind"] != "time":
            raise ValueError("Meter readings require a transient waveform or one operating-point sample")
        if reference is not None:
            other = data["variables"][signal_index(data, reference)]
            if other["kind"] != variable["kind"]:
                raise ValueError("Signal and reference must have matching units")
            samples = [a - b for a, b in zip(samples, reference_samples)]
        span = axis[-1] - axis[0]
        pairs = zip(axis, axis[1:], samples, samples[1:])
        mean = math.fsum((b - a) * (u + v) / 2 for a, b, u, v in pairs) / span if span else samples[0]
        centered = [sample - mean for sample in samples]
        intervals = zip(axis, axis[1:], centered, centered[1:])
        ac_power = math.fsum((b - a) * (u*u + u*v + v*v) / 3 for a, b, u, v in intervals) / span if span else 0.0
        return {"signal": signal, "reference": reference, "unit": variable["unit"],
                "dc": mean, "true_rms": math.hypot(mean, math.sqrt(ac_power)), "ac_rms": math.sqrt(ac_power),
                "min": min(samples), "max": max(samples), "peak_to_peak": max(samples)-min(samples)}

    @server.server.tool()
    @server.checked
    def native_read_waveform_cursors(raw_path: str, signal: str, positions: tuple[float, float],
                                     quantity: Literal["value", "magnitude", "phase_deg", "gain_db"] = "value",
                                     reference: str | None = None) -> dict:
        """Read two cursors and their deltas from a Multisim RAW trace. Positions are seconds or hertz."""
        data, axis, samples, references = measured_series(raw_path, signal, reference, None, None)
        if quantity == "value" and (data["complex"] or reference is not None):
            raise ValueError("Use value for one real trace. Use magnitude or phase for AC data.")
        if quantity != "value" and not data["complex"]:
            raise ValueError("Magnitude, phase and gain cursors require AC data")
        axis_variable = data["variables"][0]
        unit = data["variables"][signal_index(data, signal)]["unit"]
        if reference is not None:
            if data["variables"][signal_index(data, reference)]["unit"] != unit:
                raise ValueError("Signal and reference must have the same unit")
            unit = "ratio"
        points = []
        for position in positions:
            if not math.isfinite(position) or not axis[0] <= position <= axis[-1]:
                raise ValueError(f"Cursor {position} falls outside the RAW trace")
            i = bisect_left(axis, position)
            if axis[i] == position:
                sample, baseline = samples[i], references[i]
            else:
                lower, upper = axis[i - 1], axis[i]
                fraction = (position - lower) / (upper - lower)
                sample = samples[i - 1] + fraction * (samples[i] - samples[i - 1])
                baseline = references[i - 1] + fraction * (references[i] - references[i - 1])
            if reference is not None:
                if baseline == 0:
                    raise ValueError(f"Zero reference at cursor {position}")
                sample /= baseline
            if quantity == "magnitude":
                sample = abs(sample)
            elif quantity == "phase_deg":
                if sample == 0:
                    raise ValueError(f"Phase is undefined at cursor {position}")
                sample = math.degrees(math.atan2(sample.imag, sample.real))
                unit = "deg"
            elif quantity == "gain_db":
                if sample == 0:
                    raise ValueError(f"Gain is undefined in dB at cursor {position}")
                sample = 20 * math.log10(abs(sample))
                unit = "dB"
            points.append({"x": position, "y": sample})
        delta_y = points[1]["y"] - points[0]["y"]
        return {"cursors": points, "delta_x": positions[1] - positions[0], "delta_y": delta_y,
                "x_unit": axis_variable["unit"], "y_unit": unit, "quantity": quantity}

    @server.server.tool()
    @server.checked
    def native_export_lab_plot(raw_path: str, signal: str, reference: str | None = None,
                               start: float | None = None, stop: float | None = None,
                               output_path: str | None = None, overwrite: bool = False) -> CallToolResult:
        """Plot a transient or DC sweep trace, or AC magnitude and phase. Omit output_path for inline PNG, or pass an absolute .png path."""
        data, axis, samples, reference_samples = measured_series(raw_path, signal, reference, start, stop)
        if data["complex"]:
            gains, phases = response_vectors(axis, samples, reference_samples)
            traces, x_label = [("Gain [dB]", gains), ("Phase [deg]", phases)], "Frequency [Hz]"
        else:
            if reference is not None:
                other = data["variables"][signal_index(data, reference)]
                if other["kind"] != data["variables"][signal_index(data, signal)]["kind"]:
                    raise ValueError("Signal and reference must have matching units")
                samples = [a - b for a, b in zip(samples, reference_samples)]
            x, y = data["variables"][0], data["variables"][signal_index(data, signal)]
            traces, x_label = [(f"{signal} [{y['unit'] or y['kind']}]", samples)], f"{x['name']} [{x['unit'] or x['kind']}]"
        image = waveform_plot(axis, traces, x_label, log_axis=data["complex"],
                              output_path=output_path, overwrite=overwrite)
        metadata = {"plot": data["plot"], "signal": signal, "reference": reference, "points": len(axis)}
        if output_path is not None:
            return CallToolResult(content=[], structured_content={**metadata, "path": image})
        return CallToolResult(content=[ImageContent(type="image", mime_type="image/png", data=image)],
                              structured_content=metadata)

    @server.server.tool()
    @server.checked
    def native_configure_grapher_outputs(analysis_type: Literal["AC", "TRAN", "PSWEEP"],
                                         outputs: list[str] | None = None,
                                         save_to_source: bool = False) -> dict:
        """List or select the saved signals shown in the Multisim Grapher. Names come from the active circuit's analysis catalog. Pass output names such as V(out) to replace the selection. Save to the working file only when requested."""
        if save_to_source and outputs is None:
            raise ValueError("Provide outputs when saving an updated selection")
        host = server.host
        with host.lock:
            result = host.simulation_settings("analysis", analysis_type)
            if outputs is not None:
                changes = grapher_outputs(result["fields"], outputs)
                result = host.simulation_settings("analysis", analysis_type, changes,
                                                  save_to_source=save_to_source,
                                                  expected_revision=result["revision"])
        return {"analysis_type": analysis_type, "outputs": grapher_outputs(result["fields"]),
                "revision": result["revision"], "saved_to_file": result["saved_to_file"]}

    @server.server.tool()
    @server.checked
    def native_configure_grapher_sweep_values(values: list[float] | None = None,
                                              save_to_source: bool = False) -> dict:
        """Get or replace the explicit value list (in SI units) of the device selected in the saved Multisim Parameter Sweep (PSWEEP). Keeps the selected device, parameter, inner analysis and output signals. Omit values to inspect."""
        require_grapher_profile(bridge.INSTALL)
        if values is None and save_to_source:
            raise ValueError("Provide values when saving a sweep")
        if values is not None and (not values or not all(math.isfinite(value) for value in values)):
            raise ValueError("Provide a nonempty list of finite sweep values")
        host = server.host
        with host.lock:
            if values is None:
                return host.call("labGrapherSweepValues")
            if host.interactive_status()["state_name"] in ("running", "paused"):
                raise RuntimeError("Stop simulation before updating the sweep values")
            checkpoint = host.checkpoint()
            try:
                result = host.call("labGrapherSweepValues", {"values": values})
                host.call("markModified")
                if save_to_source:
                    result["save"] = host._save_source()
            except Exception:
                host.restore(checkpoint)
                raise
            host.undo_stack.append(checkpoint)
            host.redo_stack.clear()
            return {**result, "saved_to_file": save_to_source}

    @server.server.tool()
    @server.checked
    def native_run_grapher(analysis_type: Literal["AC", "TRAN", "PSWEEP"],
                           output_path: str | None = None, overwrite: bool = False,
                           timeout: float = 20) -> CallToolResult:
        """Run the active working copy's saved AC, transient, or parameter-sweep analysis in Multisim and capture the real Grapher page. Set outputs and analysis options first with native_simulation_settings. Omit output_path for an inline PNG. Use native_export_lab_plot for a plot rendered from RAW data."""
        require_grapher_profile(bridge.INSTALL)
        if not math.isfinite(timeout) or not 1 <= timeout <= 45:
            raise ValueError("timeout must be between 1 and 45 seconds")
        with server.host.lock:
            metadata, image = run_saved_grapher(server.host, analysis_type, timeout, output_path, overwrite)
        content = [ImageContent(type="image", mime_type="image/png", data=image)] if image else []
        return CallToolResult(content=content, structured_content=metadata)

    @server.server.tool()
    @server.checked
    def native_export_grapher(output_path: str | None = None, overwrite: bool = False,
                             region: tuple[int, int, int, int] | None = None) -> CallToolResult:
        """Capture the selected native Grapher page. Optionally crop with [left, top, right, bottom] in full PNG pixels, e.g. for separate magnitude and phase images."""
        require_grapher_profile(bridge.INSTALL)
        with server.host.lock:
            server.host.call("circuitState")
            metadata, image = grapher_image(server.host.process.pid, output_path, overwrite, region)
        content = [ImageContent(type="image", mime_type="image/png", data=image)] if image else []
        return CallToolResult(content=content, structured_content=metadata)

    @server.server.tool()
    @server.checked
    def native_set_grapher_cursors(visible: bool = True, positions: tuple[float, float] | None = None) -> dict:
        """Show or hide native cursors. Pass both X positions in seconds or hertz to position them."""
        require_grapher_profile(bridge.INSTALL)
        if positions is not None and not visible:
            raise ValueError("Positions require visible cursors")
        with server.host.lock:
            server.host.call("circuitState")
            pid = server.host.process.pid
            if positions is not None:
                return position_grapher_cursors(pid, positions)
            return set_grapher_cursors(pid, visible)

    @server.server.tool()
    @server.checked
    def native_export_grapher_cursor_table(output_path: str | None = None,
                                           overwrite: bool = False) -> CallToolResult:
        """Capture the real Grapher cursor readout as a separate PNG."""
        require_grapher_profile(bridge.INSTALL)
        with server.host.lock:
            server.host.call("circuitState")
            metadata, image = grapher_cursor_readout(server.host.process.pid, output_path, overwrite)
        content = [ImageContent(type="image", mime_type="image/png", data=image)] if image else []
        return CallToolResult(content=content, structured_content=metadata)

    @server.server.tool()
    @server.checked
    def native_read_multimeter_panel(component_ref: str) -> dict:
        """Read the actual XMM front-panel value and unit. Start interactive simulation and open the saved instrument panel first. ready=false means its display has not reported a number."""
        if not re.fullmatch(r"XMM[A-Za-z0-9_]+", component_ref, re.IGNORECASE):
            raise ValueError("Use a specific XMM instrument reference")
        host = server.host
        with host.lock:
            circuit = host.call("circuitState")
            if sum(part["ref"].casefold() == component_ref.casefold() for part in circuit["components"]) != 1:
                raise ValueError("Expected one matching multimeter on the active sheet")
            return read_multimeter_panel(host.process.pid, component_ref)

    @server.server.tool()
    @server.checked
    def native_capture_lab_panel(component_ref: str, output_path: str | None = None,
                                 overwrite: bool = False) -> CallToolResult:
        """Capture the real open XSC oscilloscope, XFG generator or XMM multimeter dialog in the active Multisim project. The panel may be opened on load with com_configure_lab_instrument(show_panel). Returns the visible readout when available and a PNG."""
        if not re.fullmatch(r"X(?:SC|FG|MM)[A-Za-z0-9_]+", component_ref, re.IGNORECASE):
            raise ValueError("Use a specific XSC, XFG or XMM instrument reference")
        with server.host.lock:
            circuit = server.host.call("circuitState")
            if sum(part["ref"].casefold() == component_ref.casefold() for part in circuit["components"]) != 1:
                raise ValueError("Expected one matching instrument on the active sheet")
            metadata, image = capture_panel(server.host.process.pid, component_ref, output_path, overwrite)
        content = [ImageContent(type="image", mime_type="image/png", data=image)] if image else []
        return CallToolResult(content=content, structured_content=metadata)

    server.server.remove_tool("native_open_copy")
    server.server.remove_tool("native_create_circuit")
    server.server.remove_tool("native_close_copy")
    server.server.remove_tool("native_save_copy")

    @server.server.tool()
    @server.checked
    def native_open_copy(source_path: str, output_path: str | None = None, include_parameters: bool = False) -> dict:
        """Open a comparison copy. Omit output_path for a system-temp working file. An explicit output_path must be an unused absolute .ms14 path. Results include the working path and circuit state."""
        host = server.host
        with host.lock:
            opened = open_with_output(lambda path: host.open_copy(source_path, path), output_path, managed_copies)
            return {**opened, "state": host.call("circuitState", {"include_parameters": include_parameters})}

    @server.server.tool()
    @server.checked
    def native_create_circuit(output_path: str | None = None, title: str = "Circuit") -> dict:
        """Create a native .ms14 design. Omit output_path for a working file in the system temp directory, or give an unused absolute path for an intended deliverable."""
        host = server.host
        with host.lock:
            opened = open_with_output(lambda path: host.create(title, path), output_path, managed_copies)
            return {**opened, "state": host.call("circuitState")}

    @server.server.tool()
    @server.checked
    def native_save_copy(output_path: str, overwrite: bool = False,
                         allow_off_page: bool = False, verify: bool = True) -> dict:
        """Save to an explicit absolute .ms14 path while stopped. In direct mode the saved file becomes the active document and replaces a gateway-managed scratch file. Comparison mode keeps its working copy. Reopen verification is enabled by default."""
        host = server.host
        with host.lock:
            previous = host.working
            result = host.save_copy(output_path, overwrite, allow_off_page, verify)
            if previous in managed_copies and previous != host.working:
                result["temporary_working_copy_removed"] = discard_managed_copy(previous, managed_copies)
            return result

    @server.server.tool()
    @server.checked
    def native_close_copy(save_changes: bool = True, discard_copy_path: str | None = None) -> dict:
        """Finish the Native session. Pass save_changes=false with the exact discard_copy_path to close a scratch tab. If the gateway chose that temporary path, it also removes the working file. Paths supplied by the client are kept. Normal close preserves the file for reuse or COM handoff."""
        host = server.host
        with host.lock:
            if discard_copy_path is None:
                return host.finish(save_changes)
            copy = Path(discard_copy_path)
            if (save_changes or not copy.is_absolute() or copy.suffix.lower() != '.ms14'
                    or host.working is None or copy.resolve() != host.working):
                raise ValueError('Use save_changes=false and the exact active working copy path')
            if host.interactive_status()['state_name'] in ('running', 'paused'):
                raise ValueError('Stop interactive simulation before discarding the working copy')
            if host.owned:
                projects = host.call('projects')['projects']
                if len(projects) != 1 or Path(projects[0]['path']).resolve() != copy.resolve():
                    raise ValueError('The owned editor must contain only the working copy')
            else:
                host.call('discardWorkingDocument', {'path': str(copy.resolve())})
            result = host.finish(False)
            return {**result, 'document_closed': True,
                    'temporary_working_copy_removed': discard_managed_copy(copy.resolve(), managed_copies)}

    server.server.remove_tool("native_get_circuit_state")
    server.server.remove_tool("native_export_image")

    @server.server.tool()
    @server.checked
    def native_export_image(output_path: str | None = None, overwrite: bool = False, dpi: int = 96,
                            scale: float = 1., region: dict[str, int] | None = None,
                            fit_content: bool | None = None, padding: int = 18,
                            show_frame: bool = False, show_grid: bool = False) -> dict:
        """View the native schematic as a PNG in the tool response. Omit output_path for a temporary preview; by default it fits the whole drawing. Pass a region to inspect a detail. Set output_path to export a PNG/BMP file with the original export options."""
        return export_schematic_image(server.host.export_image, output_path, overwrite, dpi, scale,
                                      region, fit_content, padding, show_frame, show_grid)

    @server.server.tool()
    @server.checked
    def native_get_circuit_state(include_parameters: bool = False, check_power: bool = False) -> dict:
        """Read selected-sheet geometry, components, wires, and hidden power pins with native node names. check_power=true runs native netlist diagnostics for missing global supplies and requires F5 to be stopped. Coordinates are sheet units (96 per inch)."""
        netlist = None
        if check_power:
            with server.host.lock:
                netlist, state = power_netlist(include_parameters)
        else:
            state = server.host.call("circuitStateWithPower", {"include_parameters": include_parameters})
        missing = [{"ref": part["ref"], **pin} for part in state["components"]
                   for pin in part.get("hidden_power_pins", ()) if pin["net"] is None]
        if missing:
            state["unassigned_hidden_power_pins"] = missing
        if netlist is not None:
            state["power_check"] = {"failed": bool(netlist.get("failed")), "diagnostics": netlist["diagnostics"]}
            for key in ("handles_invalidated", "handle_generation", "id_map", "unresolved_ids"):
                if key in netlist:
                    state[key] = netlist[key]
        return parameter_readback(state) if include_parameters else state

    server.server.remove_tool("native_check_netlist")

    @server.server.tool()
    @server.checked
    def native_check_netlist() -> dict:
        """Generate native SPICE and report missing or floating global supplies, including dependencies obtained from hidden pin mappings. Regenerating after topology changes can invalidate handles; use the returned state and id_map."""
        with server.host.lock:
            result, _ = power_netlist()
        return result

    server.server.remove_tool("native_check_layout")

    @server.server.tool()
    @server.checked
    def native_check_layout() -> dict:
        """Check endpoints, collisions, overlaps, tight parallel tracks and clusters of crossings. Single-pin alignment hints identify parts that can be moved to remove lead bends."""
        from multisim_native_mcp.layout import check_layout, intersects
        from multisim_unified_mcp.wiring import (
            crossing_cluster_issues, label_move_hints, pin_alignment_hints, repeated_crossing_issues, wire_body_clearance_issues,
            wire_overlaps, wire_spacing_issues,
        )

        data = server.host.call("layoutWithPowerSymbols")
        result = check_layout(data["components"], data["wires"])
        warnings = distant_power_labels(data["components"], data["wires"], data["page"], intersects)
        warnings.extend(wire_overlaps(data["wires"]))
        warnings.extend(wire_spacing_issues(data["wires"]))
        from multisim_unified_mcp.drafting import drawing_review
        from multisim_unified_mcp.wiring import distinct_wire_crossings
        pairs = list(distinct_wire_crossings(data["wires"]))
        warnings.extend(repeated_crossing_issues(data["wires"], pairs))
        warnings.extend(crossing_cluster_issues(data["wires"], pairs))
        result["drafting"] = drawing_review(data["wires"], pairs)
        crossings = {(issue['wire'], issue['component']) for issue in result['issues']
                     if issue['kind'] == 'wire_crosses_component'}
        warnings.extend(issue for issue in wire_body_clearance_issues(data['components'], data['wires'], intersects)
                        if (issue['wire'], issue['component']) not in crossings)
        result["issues"].extend(warnings)
        result["warnings"] += len(warnings)
        result["passed"] = not result["issues"]
        result["label_move_hints"] = label_move_hints(
            {**data, "page": {"bounds": data["page"]}}, result["issues"], intersects
        )
        single_pin = {part['id'] for part in data['components'] if len(part['pins']) == 1 and not part.get('power_symbol')}
        result['pin_alignment_hints'] = pin_alignment_hints({**data, 'page': {'bounds': data['page']}}, single_pin)
        return result

    @server.server.tool()
    @server.checked
    def native_simplify_branches(wire_ids: list[str] | None = None, apply: bool = False,
                                 rebuild_network: bool = False) -> dict:
        """Preview factoring shared fan-out segments. Set rebuild_network=true and pass one wire ID to preview a new shared trunk for its full visible network. User-named wires are preserved. apply=true uses an undoable edit, verifies terminal groups, and does not save."""
        from multisim_unified_mcp.wiring import plan_shared_trunks, terminal_groups

        with server.host.lock:
            state = server.host.call("branchState")
            requested = None if wire_ids is None else set(wire_ids)
            if requested is not None:
                missing = requested - {wire["id"] for wire in state["wires"]}
                if missing:
                    raise ValueError(f"Unknown wire IDs: {', '.join(sorted(missing))}")
            if rebuild_network:
                from multisim_native_mcp.layout import check_layout, intersects
                from multisim_unified_mcp.network_routing import plan_network_trunk

                if requested is None or len(requested) != 1:
                    raise ValueError('Select one wire ID to rebuild its network')
                plan = plan_network_trunk(state, next(iter(requested)), intersects)
                operations = plan.pop('operations', [])
                if apply and operations:
                    before = server.host.call('circuitState')
                    result = apply_reviewed_layout(
                        server.host, (layout_identity(server.host, before), operations, terminal_groups(before['wires'])),
                        check_layout, intersects, service.NativeEditError,
                    )
                    return {**plan, **result}
                return {**plan, 'applied': False}
            changes, operations = plan_shared_trunks(state, requested)
            applied = bool(apply and operations)
            if applied:
                server.host.edit_sequence([*operations, {"operation": "repair_wire_geometry"}], {})
                after = server.host.call("circuitState")
                if terminal_groups(state["wires"]) != terminal_groups(after["wires"]):
                    recovery = server.host.history("undo")
                    raise service.NativeEditError("Branch edit changed native terminal groups and was undone", recovery)
        return {"applied": applied, "changes": changes, "length_removed": sum(c["length_removed"] for c in changes),
                "bends_removed": sum(c["bends_removed"] for c in changes)}

    @server.server.tool()
    @server.checked
    def native_upright_labels(component_refs: list[str]) -> dict:
        """Correct reflected reference and value text without moving components, pins or wires. Existing label centers are kept. The change is undoable."""
        if not component_refs:
            return {"changed": []}
        result = server.host.batch([{"operation": "uprightLabels", "arguments": {"refs": component_refs}}])
        return result["results"][0]

    @server.server.tool()
    @server.checked
    def native_plan_parallel_trunk(load_pins: dict[str, str], trunk_y: int | None = None,
                                   reuse_existing: bool = False, apply: bool = False) -> dict:
        """Preview same-net vertical taps. reuse_existing replaces the selected single-feed branch with drops from an existing same-net span. Optional trunk_y selects the 9-unit sheet coordinate. With apply=true, apply the chosen plan in one undoable edit, verify native terminal groups, and leave saving to the caller."""
        from multisim_native_mcp.layout import intersects
        from multisim_unified_mcp.wiring import plan_parallel_trunk, terminal_groups

        host = server.host
        with host.lock:
            state = host.call("branchState")
            plan = plan_parallel_trunk(state, load_pins, intersects, trunk_y, reuse_existing)
            if not apply or "reason" in plan:
                return plan
            operations = plan.get("operations")
            if operations is None:
                operations = [{"operation":"move_junction", "arguments": move} for move in plan["junction_moves"]]
                operations.extend({"operation":"route_wire", "arguments": route} for route in plan["routes"])
            host.edit_sequence([*operations, {"operation":"repair_wire_geometry"}], {})
            if terminal_groups(state["wires"]) != terminal_groups(host.call("circuitState")["wires"]):
                recovery = host.history("undo")
                raise service.NativeEditError("Trunk edit changed native terminal groups and was undone", recovery)
            return {**plan, "applied": True}

    @server.server.tool()
    @server.checked
    def native_simplify_wiring(wire_ids: list[str] | None = None, apply: bool = False,
                               placement_refs: list[str] | None = None, include_obstacle_routes: bool = False) -> dict:
        """Preview clearer orthogonal routes with at least one grid step of symbol clearance except outward pin leads. Then prefer less overlap, fewer point contacts and bends, and shorter length. Preserve native endpoints and pin approach directions. Use include_obstacle_routes with explicit wire_ids to compare upstream routes. apply=true edits routes in one undoable batch."""
        from multisim_native_mcp.layout import intersects, plan_wire
        from multisim_unified_mcp.wiring import pin_alignment_hints, plan_shorter_wires

        with server.host.lock:
            state = server.host.call("circuitState")
            requested = None if wire_ids is None else set(wire_ids)
            if requested is not None:
                missing = requested - {wire["id"] for wire in state["wires"]}
                if missing:
                    raise ValueError(f"Unknown wire IDs: {', '.join(sorted(missing))}")
            extra_routes = {}
            if include_obstacle_routes:
                if not requested:
                    raise ValueError("Specify wire_ids when comparing obstacle routes")
                for wire in state["wires"]:
                    if wire["id"] not in requested:
                        continue
                    try:
                        points = plan_wire(state["components"], wire)["points"]
                    except ValueError:
                        continue
                    extra_routes[wire["id"]] = [[(point["x"], point["y"]) for point in points]]
            changes = plan_shorter_wires(state, intersects, requested, extra_routes)
            placement = pin_alignment_hints(state, set(placement_refs)) if placement_refs else None
            applied = bool(apply and changes)
            if applied:
                server.host.batch([
                    {"operation": "route_wire", "arguments": {"wire_id": change["wire_id"], "points": change["points"]}}
                    for change in changes
                ], atomic=True)
        result = {"applied": applied, "changes": changes,
                  "bends_removed": sum(change["bends_before"] - change["bends_after"] for change in changes)}
        if placement is not None:
            result["alignment_hints"] = placement
        return result

    @server.server.tool()
    @server.checked
    def native_plan_local_routing(wire_ids: list[str] | None = None, component_refs: list[str] | None = None,
                                  apply: bool = False, include_neighbors: bool = False) -> dict:
        """Compare routes for 1–16 nearby wires, with all pins and junctions fixed. Select wire_ids or wires incident on component_refs. include_neighbors also considers wires that cross or run too close to the selection. Compare intersections, symbol and track spacing, bends and length. apply=true applies the best combination as an undoable batch without saving."""
        from multisim_native_mcp.layout import intersects
        from multisim_unified_mcp.sheet_routing import competing_wires, shared_channel_options
        from multisim_unified_mcp.wiring import plan_local_routing, repeated_crossing_issues, terminal_groups

        if bool(wire_ids) == bool(component_refs):
            raise ValueError("Select wire_ids or component_refs")
        host = server.host
        with host.lock:
            state = host.call("circuitState")
            if component_refs:
                requested = set(component_refs)
                unknown = requested - {part['ref'] for part in state['components']}
                if unknown:
                    raise ValueError(f"Unknown component references: {', '.join(sorted(unknown))}")
                selected = {wire['id'] for wire in state['wires'] if any(
                    wire[key].get('ref') in requested for key in ('source', 'target'))}
            else:
                selected = set(wire_ids or ())
            if include_neighbors and 0 < len(selected) < 16:
                selected |= competing_wires(state, selected)
            if include_neighbors and 1 <= len(selected) <= 16 and selected <= {w['id'] for w in state['wires']}:
                result = plan_local_routing(state, intersects, selected,
                                            extra_routes=shared_channel_options(state, selected),
                                            preserve_parallel_spacing=True)
            else:
                result = plan_local_routing(state, intersects, selected)
                if result['baseline']['repeated_crossings'] and any(
                    selected.intersection(issue['wire_ids']) for issue in repeated_crossing_issues(state['wires'])
                ):
                    result = plan_local_routing(state, intersects, selected,
                                                extra_routes=shared_channel_options(state, selected),
                                                preserve_parallel_spacing=True)
            if include_neighbors:
                result['selected_wire_ids'] = sorted(selected)
            if not apply or not result['alternatives']:
                return {**result, 'applied': False}
            host.batch([{'operation':'route_wire', 'arguments':change}
                        for change in result['alternatives'][0]['changes']], atomic=True)
            if terminal_groups(state['wires']) != terminal_groups(host.call('circuitState')['wires']):
                recovery = host.history('undo')
                raise service.NativeEditError('Local routing changed native terminal groups and was undone', recovery)
            return {**result, 'applied': True}

    @server.server.tool()
    @server.checked
    def native_preview_ordered_wiring(pairs: list[tuple[tuple[str,str], tuple[str,str]]],
                                      reserved_columns: list[int] | None = None,
                                      supply_load_pins: dict[str,str] | None = None) -> dict:
        """Preview 2–8 ordered horizontal pin pairs using separate vertical channels. Each pair is [[source_ref,pin],[target_ref,pin]]. Reserve columns for adjacent signals. Free pin pairs are connected, existing direct wires are rerouted. Optionally merge selected supply loads onto an existing same-net trunk in the same plan. Use native_apply_layout_plan to apply the returned plan_id."""
        from multisim_native_mcp.layout import intersects
        from multisim_unified_mcp.wiring import plan_ordered_wiring, plan_parallel_trunk, terminal_groups

        host = server.host
        with host.lock:
            state = host.call('circuitState')
            ordered = plan_ordered_wiring(state,pairs,intersects,reserved_columns or ())
            if 'reason' in ordered:
                return ordered
            supply = None
            operations = ordered.pop('operations')
            if supply_load_pins:
                supply = plan_parallel_trunk(host.call('branchState'),supply_load_pins,intersects,reuse_existing=True)
                if 'reason' in supply:
                    return {**ordered,'supply':supply,'reason':'Supply trunk has no feasible plan'}
                operations.extend(supply.pop('operations'))
            identity = layout_identity(host,state)
            expected = terminal_groups(state['wires'] + ordered.pop('new_links'))
            ident = register_layout_plan(layout_plans,identity,operations,expected)
            return {**ordered,'supply':supply,'plan_id':ident}

    @server.server.tool()
    @server.checked
    def native_preview_reference_routing(routes: dict[str, list[tuple[StrictInt, StrictInt]]]) -> dict:
        """Preview exact orthogonal paths for existing native wire IDs: {wire_id: [[x,y], ...]}. Coordinates are native sheet units in source-to-target order and must include the current pin or junction positions. Does not create or move junctions. No changes are made unless you apply the returned plan_id using native_apply_layout_plan."""
        from multisim_native_mcp.layout import check_layout, intersects
        from multisim_unified_mcp.layout_workflow import reference_route_preview
        from multisim_unified_mcp.wiring import terminal_groups

        host = server.host
        with host.lock:
            state = host.call('circuitState', {'include_nets': True})
            result, operations, exact_routes = reference_route_preview(state, routes, check_layout, intersects)
            if operations:
                result['plan_id'] = register_layout_plan(layout_plans, layout_identity(host, state), operations,
                                                        terminal_groups(state['wires']), exact_routes=exact_routes)
            return result

    @server.server.tool()
    @server.checked
    def native_apply_layout_plan(plan_id: str, image_prefix: str | None = None,
                                 region: dict[str,int] | None = None) -> dict:
        """Apply a reviewed wiring or placement plan as one undoable edit. Reject a stale document. Undo if terminal groups or layout checks fail. An absolute image_prefix exports before/after PNGs with the same region and scale. Does not save the circuit."""
        from multisim_native_mcp.layout import check_layout, intersects

        host = server.host
        with host.lock:
            if plan_id not in layout_plans:
                raise ValueError('Unknown or already applied layout plan. Generate a fresh preview.')
            result = apply_reviewed_layout(host,layout_plans[plan_id],check_layout,intersects,
                                           service.NativeEditError,image_prefix,region)
            layout_plans.pop(plan_id)
            return result

    @server.server.tool()
    @server.checked
    def native_plan_local_placement(movable_refs: list[str] | None = None, movable_junction_ids: list[str] | None = None,
                                    wire_ids: list[str] | None = None,
                                    candidates: dict[str, dict[str, tuple[int,int]]] | None = None,
                                    fixed_refs: list[str] | None = None) -> dict:
        """Preview joint placement and routing for 1–3 movable parts. Pass only wire_ids from a crowded crossing region to infer movable feeders and nearby junctions. fixed_refs locks parts in that mode. With explicit movable_refs, wire_ids can add stationary-end wires. Compare with fixed placement. Apply a reviewed candidate with native_apply_layout_plan."""
        from multisim_native_mcp.layout import intersects, orthogonal_path
        from multisim_unified_mcp.sheet_layout import sheet_unit_references
        from multisim_unified_mcp.sheet_routing import crossing_placement_candidates, rank_crossing_placements
        from multisim_unified_mcp.wiring import plan_local_placement, terminal_groups

        host = server.host
        with host.lock:
            original = host.call('circuitState')
            state, component_ids = sheet_unit_references(original)
            inferred = movable_refs is None
            if inferred:
                if candidates is not None or movable_junction_ids is not None:
                    raise ValueError('Provide movable_refs with explicit moves or junctions')
                movable_refs, movable_junction_ids, candidates = crossing_placement_candidates(
                    state, set(wire_ids or ()), set(fixed_refs or ()))
                if not movable_refs:
                    return {'recommended': None, 'reason': 'No movable feeder fits the selected wire scope'}
            elif fixed_refs:
                raise ValueError('Use fixed_refs when inferring movable parts from wire_ids')
            result = plan_local_placement(state,intersects,orthogonal_path,movable_refs,movable_junction_ids or (),
                                          wire_ids or (),candidates)
            if inferred:
                result.update(movable_refs=movable_refs, movable_junction_ids=movable_junction_ids)
                rank_crossing_placements(state, result)
            identity = layout_identity(host,original)
            expected = terminal_groups(original['wires'])
            for candidate in [result['fixed'],*result['candidates']]:
                if 'routes' not in candidate:
                    continue
                operations = placement_operations(state, {**candidate, 'moves': candidate.get('moves', {})}, component_ids)
                candidate['plan_id'] = register_layout_plan(layout_plans,identity,operations,expected)
            return result

    @server.server.tool()
    @server.checked
    def native_verify_schematic_nets(expected_nets: dict[str, list[tuple[str, str]]],
                                     strict: bool = True) -> dict:
        """Verify the active schematic against {name: [[component_ref, pin], ...]}. Reference names may differ from native net names. Reports missing, ambiguous, unconnected, split, and merged terminals or nets. Strict mode detects undeclared pins on the specified nets. Use a component ID for repeated references. Read-only."""
        from multisim_unified_mcp.schematic_verification import verify_schematic_nets

        return verify_schematic_nets(server.host.get_connectivity(), expected_nets, strict)

    @server.server.tool()
    @server.checked
    def native_plan_sheet_layout(blocks: dict[str, list[str]] | None = None, fixed_refs: list[str] | None = None,
                                 canvas: tuple[int, int] | None = None,
                                 supply_load_pins: dict[str, str] | None = None,
                                 planned_nets: dict[str, list[tuple[str, str]]] | None = None,
                                 wire_planned_nets: bool = False, compact: bool = False) -> dict:
        """Preview whole-sheet placement and wiring on a working copy. Before wiring, pass planned_nets as {name: [[ref, pin], ...]} with the driving pin first. Preview straight and staggered placements and the paths for each planned net. By default the plan moves parts and preserves existing connections. With wire_planned_nets=true, the plan also connects the free pins, sharing routes at native junctions. Use visible unit labels such as U1A and fixed_refs to lock parts. compact=true keeps the preferred candidate and summarizes alternatives."""
        from multisim_native_mcp.layout import check_layout, intersects, orthogonal_path
        from multisim_unified_mcp.network_routing import planned_network_operations
        from multisim_unified_mcp.prewire_layout import plan_unwired_sheet
        from multisim_unified_mcp.sheet_layout import (
            infer_layout_blocks, plan_sheet_layout, sheet_canvas, sheet_unit_references,
        )
        from multisim_unified_mcp.wiring import plan_parallel_trunk, preview_route_state, terminal_groups

        host = server.host
        with host.lock:
            if wire_planned_nets and not planned_nets:
                raise ValueError('wire_planned_nets requires planned_nets')
            original = host.call('circuitState')
            state, component_ids = sheet_unit_references(original)
            inferred = blocks is None
            if inferred:
                blocks, power_refs = infer_layout_blocks(state)
                fixed_refs = sorted(set(fixed_refs or ()) | set(power_refs))
            if planned_nets is not None:
                if supply_load_pins is not None:
                    raise ValueError('Use planned_nets for free pins and supply_load_pins for an existing rail')
                expanded, resize = sheet_canvas(state, canvas)
                refs = {ref for members in blocks.values() for ref in members}
                if (refs | set(fixed_refs or ())) - {part['ref'] for part in state['components']}:
                    raise ValueError('Use unambiguous component references from the active sheet')
                result = plan_unwired_sheet(expanded, planned_nets, refs - set(fixed_refs or ()), intersects,
                                            orthogonal_path, check_layout, blocks=blocks)
            else:
                result, resize = plan_sheet_layout(state, blocks, fixed_refs or (), canvas, intersects,
                                                   orthogonal_path, check_layout)
            result.update(blocks=blocks, fixed_refs=fixed_refs or [], blocks_inferred=inferred)
            candidates = {candidate['name']: candidate for candidate in result['candidates']}
            branch_state = sheet_unit_references(host.call('branchState'))[0] if supply_load_pins else None
            for name in result['ranked']:
                candidate = candidates[name]
                operations = placement_operations(state, candidate, component_ids)
                if resize:
                    operations.insert(0, resize)
                if branch_state is not None:
                    projected = preview_route_state(branch_state, candidate['moves'],
                                                    candidate.get('junction_moves', {}), candidate['routes'])
                    supply = plan_parallel_trunk(projected, supply_load_pins, intersects, reuse_existing=True)
                    if 'reason' in supply:
                        candidate['supply'] = supply
                        continue
                    operations.extend(supply.pop('operations'))
                    candidate['supply'] = supply
                expected = terminal_groups(original['wires'])
                if wire_planned_nets:
                    projected = preview_route_state(expanded, candidate['moves'], {}, candidate['routes'])
                    try:
                        wiring, new_groups = planned_network_operations(projected, candidate['planned_routes'])
                    except ValueError as exc:
                        candidate['wiring_reason'] = str(exc)
                        continue
                    operations.extend(wiring)
                    expected |= new_groups
                    candidate['planned_net_count'] = len(new_groups)
                    candidate['planned_native_junctions'] = sum(edit['operation'] == 'split_wire' for edit in wiring)
                    operations.extend({'operation': 'move_component_label', 'arguments': {
                        key: move[key] for key in ('component_ref', 'kind', 'x', 'y')
                    }} for move in candidate.get('label_moves', ()))
                candidate['plan_id'] = register_layout_plan(
                    layout_plans, layout_identity(host, original), operations, expected)
                result['recommended'] = name
                break
            else:
                result['recommended'] = None
            if compact:
                from multisim_unified_mcp.drafting import compact_plan
                return compact_plan(result)
            return result

    @server.server.tool()
    @server.checked
    def native_plan_component_group(component_refs: list[str], axis: Literal['column', 'row'] = 'column',
                                    spacing: int | None = None) -> dict:
        """Preview aligned, evenly spaced parts in existing visual order. Apply selected component_moves with native_edit_batch, reroute affected wires, then call again for common collision-free reference/value label positions. Spacing is a grid multiple in sheet units, inferred from the group by default. Read-only."""
        from multisim_native_mcp.layout import intersects
        from multisim_unified_mcp.wiring import plan_component_group

        state = server.host.call("circuitState")
        return plan_component_group(state, set(component_refs), axis, intersects, spacing)

    @server.server.tool()
    @server.checked
    def native_compare_placements(candidates: dict[str, dict[str, tuple[int, int]]] | None = None,
                                  component_refs: list[str] | None = None) -> dict:
        """Compare named placement plans or generate layouts for a selected parallel fan-out block. Use component_refs alone for automatic plans connecting two horizontal stages with repeated vertical taps. Each lane reserves a separate track. With explicit candidates, keys are component references or junction IDs and offsets are 9-unit grid steps. Pass component_refs to include module-only metrics. Read-only. Apply reviewed moves and routes through native_edit_batch."""
        from multisim_native_mcp.layout import check_layout, intersects, orthogonal_path
        from multisim_unified_mcp.wiring import compare_placements, module_placement_proposals

        if not candidates and not component_refs:
            raise ValueError("Provide named placement candidates or select module components")
        state = server.host.call("circuitState")
        if candidates:
            proposals = [{"name": name, "moves": moves} for name, moves in candidates.items()]
            return compare_placements(state, proposals, intersects, orthogonal_path, component_refs)
        proposals, lanes = module_placement_proposals(state, set(component_refs))
        result = compare_placements(state, proposals, intersects, orthogonal_path, component_refs, check_layout)
        result["detected_lanes"] = lanes
        if not lanes:
            result["reason"] = "No repeated three-way branches connecting two horizontal stages and vertical taps"
        return result

    @server.server.tool()
    @server.checked
    def native_handoff_context() -> dict:
        """Read the current document identity for a gateway handoff."""
        host = server.host
        return {**host.document_context(), "project_path": host.call("inspect")["projectPath"]}

    @cache
    def logic_profile_matches():
        try:
            return (server.host.runtime_status()["compatible"]
                    and bridge.sha256(bridge.INSTALL / "interact.dll") == INTERACT_SHA256)
        except OSError:
            return False

    def require_logic_profile():
        if not logic_profile_matches():
            raise RuntimeError("Logic I/O requires the tested Multisim 14.3.1500.0 runtime and interact.dll")

    @server.server.tool()
    @server.checked
    def native_logic_profile_status() -> dict:
        """Check the pinned interactive-logic build profile without opening a document."""
        return {"compatible": logic_profile_matches()}

    @server.server.tool()
    @server.checked
    def native_set_logic_input(component_ref: str, state: Literal[0, 1]) -> dict:
        """Set a stock INTERACTIVE_DIGITAL_CONSTANT during a running F5 simulation."""
        require_logic_profile()
        return server.host.call("setLogicInput", {"ref": component_ref, "state": state})

    @server.server.tool()
    @server.checked
    def native_set_lab_dip_switch(component_ref: str, closed: bool) -> dict:
        """Open or close the stock DIPSW1 during interactive simulation."""
        require_logic_profile()
        return server.host.call("setLabDipSwitch", {"ref": component_ref, "closed": closed})

    @server.server.tool()
    @server.checked
    def native_read_schematic_meter(component_ref: str, timeout: float = 10) -> dict:
        """Read the live numeric value sent to a stock schematic AMMETER or VOLTMETER label."""
        require_logic_profile()
        if not math.isfinite(timeout) or not 0 <= timeout <= 60:
            raise ValueError("timeout must be between 0 and 60 seconds")
        host = server.host
        arguments = {"ref": component_ref, "watch_id": uuid4().hex}
        deadline = monotonic() + timeout
        try:
            while True:
                status = host.call("simulationInfo")
                if status["error_count"]:
                    raise RuntimeError(status.get("error_text") or "Interactive simulation reported a native error")
                if status["state"] != 1:
                    raise ValueError("Start or resume interactive simulation before reading the meter")
                result = host.call("labIndicatorReadout", arguments)
                if result["samples"] or monotonic() >= deadline:
                    return {**result, "ready": result["samples"] > 0}
                sleep(0.12)
        finally:
            host.call("labStopIndicatorWatch", {"watch_id": arguments["watch_id"]})

    @server.server.tool()
    @server.checked
    def native_read_logic_indicators(component_refs: list[str]) -> dict:
        """Read the actual illuminated state of stock PROBE_DIG_RED indicators in F5."""
        require_logic_profile()
        return server.host.call("readLogicIndicators", {"refs": component_refs})

    @server.server.tool()
    @server.checked
    def native_f5_logic_snapshot(
        input_refs: list[str], changes: dict[str, Literal[0, 1]], indicator_refs: list[str],
    ) -> dict:
        """Read or set F5 logic inputs and take a same-dispatch clock and output snapshot."""
        require_logic_profile()
        return server.host.call("f5LogicSnapshot", {
            "input_refs": input_refs, "changes": changes, "indicator_refs": indicator_refs,
        })

    server.main()


if __name__ == "__main__":
    import sys

    # The gateway starts this script in the isolated Native Python environment.
    # Resolve our sibling modules without shadowing the Native environment's
    # dependencies with the gateway's (potentially 64-bit) site-packages.
    sys.path.append(str(Path(__file__).resolve().parent.parent))
    main()
