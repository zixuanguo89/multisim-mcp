"""Expose selected Multisim tools through one persistent stdio MCP session."""

from __future__ import annotations

import argparse
import asyncio
from importlib.metadata import PackageNotFoundError, version
from time import perf_counter

import json
import os
from pathlib import Path
import sys
import tomllib

from anyio import CancelScope
from mcp import types
from mcp.shared.exceptions import MCPError
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from pydantic import ValidationError

from .backend_calls import backend_result
from .backends import Backend, start_backends
from .snapshots import CircuitViews
from .f5_cases import VERIFY_F5_TOOL, verify_f5_cases
from .handoff import HANDOFF_TOOL, handoff_to_com
from .logic_cases import VERIFY_LOGIC_TOOL, verify_logic_cases
from .jobs import JobQueue, OUTPUTS


TOOLS = {
    "native": (
        "native_runtime_status",
        "native_open_circuit",
        "native_create_circuit",
        "native_attach",
        "native_list_projects",
        "native_get_circuit_state",
        "native_search_library",
        "native_place_component",
        "native_copy_component",
        "native_replace_component",
        "native_transform_component",
        "native_rename_component",
        "native_move_component",
        "native_move_component_label",
        "native_connect_endpoints",
        "native_split_wire",
        "native_label_wire",
        "native_add_text",
        "native_delete_object",
        "native_edit_batch",
        "native_undo",
        "native_redo",
        "native_list_sheets",
        "native_select_sheet",
        "native_save_source",
        "native_save_copy",
        "native_close_copy",
        "native_control_interactive",
        "native_start_analysis",
        "native_analysis_status",
        "native_control_analysis",
        "native_configure_interactive",
        "native_configure_sheet_display",
        "native_simulation_settings",
        "native_interactive_status",
        "native_export_interactive_image",
        "native_capture_lab_panel",
        "native_read_multimeter_panel",
        "native_set_logic_input",
        "native_set_lab_dip_switch",
        "native_read_schematic_meter",
        "native_read_logic_indicators",
        "native_open_copy",
        "native_get_parameters",
        "native_get_model",
        "native_set_model_text",
        "native_set_parameter",
        "native_configure_capacitor_initial_voltage",
        "native_check_netlist",
        "native_check_layout",
        "native_plan_wire_route",
        "native_auto_route_wire",
        "native_simplify_wiring",
        "native_plan_local_routing",
        "native_preview_reference_routing",
        "native_plan_local_placement",
        "native_plan_sheet_layout",
        "native_preview_ordered_wiring",
        "native_apply_layout_plan",
        "native_plan_component_group",
        "native_compare_placements",
        "native_simplify_branches",
        "native_plan_parallel_trunk",
        "native_upright_labels",
        "native_export_image",
        "native_run_analysis",
        "native_run_ac_sweep",
        "native_run_dc_sweep",
        "native_read_waveform",
        "native_measure_waveform",
        "native_verify_waveform",
        "native_measure_lab_response",
        "native_read_waveform_cursors",
        "native_read_lab_meter",
        "native_export_lab_plot",
        "native_configure_grapher_outputs",
        "native_configure_grapher_sweep_values",
        "native_run_grapher",
        "native_export_grapher",
        "native_set_grapher_cursors",
        "native_export_grapher_cursor_table",
        "native_run_parameter_sweep",
        "native_run_workflow",
        "native_prepare_components",
        "native_session_changes",
        "native_get_connectivity",
        "native_verify_schematic_nets",
        "native_resolve_signal",
        "native_plot_waveform",
        "native_decode_seven_segment",
        "native_workflow_status",
        "native_control_workflow",
        "native_start_experiment",
        "native_experiment_status",
        "native_list_experiments",
        "native_cancel_experiment",
        "native_retry_experiment",
        "native_export_experiment_report",
    ),
    "com": (
        "runtime_status",
        "connect",
        "disconnect",
        "open_circuit",
        "enum_components",
        "enum_inputs",
        "enum_outputs",
        "run_transient",
        "run_transient_outputs",
        "run_ac_sweep",
        "run_dc_operating_point",
        "report_netlist",
        "decode_ms14",
        "decode_ms14_file",
        "encode_ms14_file",
        "create_schematic_from_netlist",
        "list_lab_instruments",
        "configure_lab_instrument",
        "configure_ac_indicators",
        "submit_circuit_experiment",
        "submit_experiment_sweep",
        "get_experiment_job",
        "list_experiment_jobs",
        "cancel_experiment_job",
        "retry_experiment_job",
        "plan_experiment_sweep",
        "submit_design_optimization",
        "submit_global_optimization",
        "submit_natural_engineering_job",
        "register_experiment_artifacts",
        "register_sweep_artifacts",
        "measure_experiment",
        "verify_experiment_requirements",
        "export_formal_experiment_report",
        "export_experiment_artifact",
        "compare_experiment_backends",
        "compare_design_variants",
        "plan_design_options",
        "submit_autonomous_correction",
        "export_ms14_spice",
        "simulate_ms14",
        "beautify_schematic",
        "list_component_positions",
        "set_component_positions",
        "update_component_params",
    ),
}

REQUIRED_TOOLS = {
    "native": ("native_runtime_status", "native_open_circuit", "native_get_circuit_state"),
    "com": ("runtime_status", "connect", "open_circuit"),
}

DAILY_TOOLS = frozenset("""
    native_open_copy native_create_circuit native_close_copy native_save_copy
    native_get_circuit_state native_search_library native_place_component native_edit_batch
    native_check_netlist native_check_layout native_plan_sheet_layout native_apply_layout_plan native_preview_reference_routing native_verify_schematic_nets
    native_export_image native_run_grapher native_run_analysis native_read_waveform
    native_measure_waveform native_start_experiment native_experiment_status native_cancel_experiment
    native_list_experiments native_retry_experiment native_verify_f5_cases native_configure_grapher_outputs
    native_configure_grapher_sweep_values native_read_multimeter_panel native_capture_lab_panel
    native_set_grapher_cursors native_export_grapher_cursor_table native_set_lab_dip_switch
    native_read_schematic_meter com_configure_ac_indicators
    com_open_circuit com_disconnect com_run_transient com_simulate_ms14 com_export_ms14_spice
    com_beautify_schematic com_submit_circuit_experiment com_submit_experiment_sweep
    com_get_experiment_job com_list_experiment_jobs com_cancel_experiment_job com_retry_experiment_job
""".split())

WORKFLOW_TOOLS = {
    VERIFY_F5_TOOL.name: {
        "native": ("native_interactive_status", "native_control_interactive", "native_f5_logic_snapshot"),
    },
    VERIFY_LOGIC_TOOL.name: {"com": ("open_circuit",)},
}

PLACEMENT_GUIDANCE = (
    "Plan placement from the actual pin connections. Group parts by signal path and reserve room for "
    "shared trunks with short branches. Move parts when their positions cause detours or crowd labels. "
    "Align single-pin switches and indicators with the pins or junctions they serve. Leave at least two "
    "grid steps between long parallel tracks where space permits. For placed but unwired parts, preview placement "
    "and routes using native_plan_sheet_layout with planned_nets and wire_planned_nets=true. Apply the reviewed plan on the same working copy and inspect native_check_layout and the drawing."
)
DELIVERY_GUIDANCE = (
    "Use one task-scoped temporary working copy for drafts, comparisons, and retries. Omit output_path "
    "when creating or opening a temporary working copy to use the system temp directory. "
    "Preview in memory. Export trial images only when needed, "
    "into the same temporary directory. Save one clearly named final "
    "project per requested circuit or method. Keep that filename on later revisions. Put only requested "
    "deliverables in the delivery directory. Close the scratch tab and remove task-owned temporary files "
    "after delivery. Preserve originals and list the exact final files in the response."
)
LAYOUT_REVIEW_GUIDANCE = (
    "For layout work, call native_export_image without output_path to view the complete drawing before "
    "choosing what to move or reroute. Identify the specific wires, junctions or parts that need work. "
    "Before delivery, review the complete drawing at normal scale and crop a region only when detail is needed. "
    "Follow inputs through the logic to outputs, then review supply and feedback. Use layout findings to guide the review. "
    "If the model cannot view images, use the client's image viewer when available or report that visual review is pending."
)
VERIFICATION_GUIDANCE = (
    "For layout-only iterations, inspect the drawing and check affected pin-to-net assignments. "
    "Reuse prior simulation results when component parameters and pin-to-net assignments match the "
    "verified circuit. For a new circuit, an electrical change, or a request to retest, run the relevant "
    "simulation once from the final saved file."
)


STATUS_TOOL = types.Tool(
    name="gateway_status",
    description=(
        "Report backend connection state and a bounded MCP ping (reachable). "
        "A connected backend may be busy and fail to respond within 0.5 seconds. "
        "A ping does not test Multisim or open a circuit."
    ),
    input_schema={"type": "object", "properties": {}, "additionalProperties": False},
)


def configured_backends(config: dict) -> dict[str, Backend]:
    return {
        role: Backend(role, config.get(role), required)
        for role, required in REQUIRED_TOOLS.items()
    }


def tool_result(result, *, is_error=False) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False, separators=(",", ":")))],
        structured_content=result,
        is_error=is_error,
    )


async def serve(backends: dict[str, Backend]) -> None:
    async with start_backends(backends, sys.stderr):
        f5_tool = VERIFY_F5_TOOL.model_copy(update={
            "description": f"{VERIFY_F5_TOOL.description} {VERIFICATION_GUIDANCE}",
        })
        builtins = {tool.name: tool for tool in (STATUS_TOOL, HANDOFF_TOOL, VERIFY_LOGIC_TOOL, f5_tool)}
        views = CircuitViews()
        snapshot = types.Tool(name="native_circuit_view",
            description="Read fresh component summaries or changes since one of eight recent revisions. Full includes available wire details. refs filters components only.",
            input_schema={"type":"object","additionalProperties":False,"properties":{
                "since":{"type":"string"}, "refs":{"type":"array","items":{"type":"string"}},
                "detail":{"enum":["compact","full"],"type":"string"}}})
        builtins[snapshot.name] = snapshot
        root = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "multisim-unified-mcp" / "jobs"
        queue = JobQueue(os.environ.get("MULTISIM_UNIFIED_JOB_DIR") or root, backends)
        job_id = {"job_id": {"type": "string"}}
        job_tools = {
            "submit_job": ("Queue an isolated Native or offline job from a saved MS14 snapshot.", {
                "tool": {"type": "string", "enum": list(OUTPUTS)},
                "source_path": {"type": "string"}, "arguments": {"type": "object"},
                "timeout": {"type": "integer", "minimum": 1, "maximum": 7200},
            }, ["tool", "source_path"]),
            "get_job": ("Read a durable job and optionally its result.", {**job_id, "include_result": {"type":"boolean","default":True}}, ["job_id"]),
            "cancel_job": ("Cancel a queued or running job.", job_id, ["job_id"]),
            "retry_job": ("Queue a new attempt for a failed, cancelled or timed out job.", job_id, ["job_id"]),
            "list_jobs": ("List recently submitted durable jobs.", {
                "limit": {"type": "integer", "minimum": 1, "maximum": 500},
            }, []),
        }
        for name, (description, properties, required) in job_tools.items():
            builtins[name] = types.Tool(name=name, description=description, input_schema={
                "type": "object", "properties": properties, "required": required, "additionalProperties": False,
            })
        routes = {
            name if role == "native" else f"com_{name}": (backends[role], name)
            for role, names in TOOLS.items() for name in names
        }
        tools = {
            public: backend.tools[upstream].model_copy(update={"name": public})
            for public, (backend, upstream) in routes.items()
            if upstream in backend.tools and backend.session is not None
        }
        # Clients that use only tools/list also receive the workflow guidance.
        for name in (
            "native_create_circuit", "native_open_copy", "native_save_copy", "native_save_source", "native_export_image",
            "native_apply_layout_plan", "native_edit_batch", "native_plan_sheet_layout",
        ):
            if name in tools:
                tool = tools[name]
                guidance = (PLACEMENT_GUIDANCE if name in ("native_edit_batch", "native_plan_sheet_layout")
                            else DELIVERY_GUIDANCE)
                tools[name] = tool.model_copy(update={
                    "description": f"{tool.description or ''} {guidance}".strip(),
                })
        if (layout_tool := tools.get("native_check_layout")) is not None:
            tools[layout_tool.name] = layout_tool.model_copy(update={
                "description": f"{layout_tool.description or ''} {LAYOUT_REVIEW_GUIDANCE}".strip(),
            })

        # One document session per backend stays serialized. Native and COM
        # sessions are independent and can make progress at the same time.
        backend_locks = {role: asyncio.Lock() for role in backends}
        profile = os.environ.get("MULTISIM_UNIFIED_TOOL_PROFILE", "full")
        core = set("native_open_copy native_create_circuit native_save_copy native_close_copy native_get_circuit_state native_export_image native_check_layout native_check_netlist native_edit_batch native_search_library native_place_component native_plan_sheet_layout native_apply_layout_plan".split())
        profiles = {
            "daily": DAILY_TOOLS,
            "lite": core,
            "design": core | {n for n in tools if n.startswith("native_") and any(
                word in n for word in ("component", "model", "label", "parameter", "sheet", "undo", "redo", "verify_schematic"))},
            "instrument": core | {n for n in tools if any(
                word in n for word in ("lab_", "meter", "grapher", "interactive", "instrument", "com_connect", "com_disconnect", "com_open"))},
            "layout": core | {n for n in tools if n.startswith("native_") and any(
                word in n for word in ("layout","placement","routing","wire","trunk","align","simplify","wiring","component_group","labels","sheet_display","undo","redo","verify_schematic"))},
            "simulation": core | {n for n in tools if any(word in n for word in (
                "waveform","analysis","grapher","sweep","interactive","experiment","transient","simulate","probe","meter","indicator","ac_","logic","simulation_settings","parameter","lab_","com_connect","com_open","com_disconnect"))},
        }
        visible_names = profiles.get(profile, tools.keys())
        timing = os.environ.get("MULTISIM_UNIFIED_TIMING") == "1"
        native_job_controls = {
            "native_experiment_status", "native_list_experiments", "native_cancel_experiment",
            "native_analysis_status", "native_control_analysis", "native_workflow_status",
        }
        independent_com = {
            "submit_circuit_experiment", "submit_experiment_sweep", "submit_design_optimization",
            "submit_global_optimization", "submit_natural_engineering_job", "plan_experiment_sweep",
            "submit_autonomous_correction", "plan_design_options",
            "get_experiment_job", "list_experiment_jobs", "cancel_experiment_job", "retry_experiment_job",
            "decode_ms14_file", "encode_ms14_file", "configure_ac_indicators",
            "list_component_positions", "set_component_positions",
            "update_component_params", "export_ms14_spice", "simulate_ms14", "beautify_schematic",
        }

        async def list_tools(_context, _params):
            # Keep the schemas discovered at startup valid for the entire session,
            # including for clients that cache tools/list.
            visible = [tool for tool in tools.values() if tool.name in visible_names]
            return types.ListToolsResult(tools=[*builtins.values(), *visible])

        async def call_tool(_context, params):
            if not timing:
                return await invoke(params)
            start = perf_counter()
            response = await invoke(params)
            print(json.dumps(dict(tool=params.name, ms=round((perf_counter()-start)*1000,2),
                                  bytes=len(response.model_dump_json(exclude_none=True).encode()),
                                  error=bool(response.is_error))), file=sys.stderr)
            return response

        async def invoke(params):
            arguments = params.arguments or {}
            if params.name == snapshot.name:
                try:
                    async with backend_locks["native"]:
                        state = await backend_result(backends["native"], "native_get_circuit_state")
                        return tool_result(views.read(state, **arguments))
                except (RuntimeError, ValueError, TypeError, AttributeError, KeyError) as error:
                    return tool_result({"error": str(error)}, is_error=True)
            if params.name in job_tools:
                actions = {
                    "submit_job": lambda: queue.submit(arguments["tool"], arguments["source_path"],
                                                       arguments.get("arguments", {}), arguments.get("timeout", 600)),
                    "get_job": lambda: queue.status(arguments["job_id"], arguments.get("include_result", True)),
                    "cancel_job": lambda: queue.cancel(arguments["job_id"]),
                    "retry_job": lambda: queue.retry(arguments["job_id"]),
                    "list_jobs": lambda: queue.list(arguments.get("limit", 50)),
                }
                try:
                    return tool_result(await asyncio.to_thread(actions[params.name]))
                except (ValueError, KeyError, OSError, RuntimeError) as error:
                    return tool_result({"error": str(error)}, is_error=True)
            if params.name == STATUS_TOOL.name:
                probes = await asyncio.gather(*(backend.ping(timeout=0.5) for backend in backends.values()))
                statuses = {}
                for (name, backend), responded in zip(backends.items(), probes):
                    state = backend.status()
                    statuses[name] = {**state, "reachable": responded and state["available"]}
                return tool_result(statuses)
            # Both backends work on stateful Multisim sessions.
            if params.name == HANDOFF_TOOL.name:
                async with backend_locks["native"], backend_locks["com"]:
                    return await dispatch(params, arguments)
            if params.name in WORKFLOW_TOOLS:
                role = next(iter(WORKFLOW_TOOLS[params.name]))
                async with backend_locks[role]:
                    return await dispatch(params, arguments)
            lock = None
            if params.name in routes:
                backend, upstream = routes[params.name]
                if (backend.name == "native" and upstream == "native_control_workflow"
                        and arguments.get("action") == "cancel"):
                    return await dispatch(params, arguments)
                independent = native_job_controls if backend.name == "native" else independent_com
                if upstream not in independent:
                    lock = backend_locks[backend.name]
            if lock is None:
                return await dispatch(params, arguments)
            async with lock:
                return await dispatch(params, arguments)

        async def dispatch(params, arguments):
            try:
                if params.name == HANDOFF_TOOL.name:
                    return tool_result(await handoff_to_com(backends["native"], backends["com"], arguments))
                for role, required in WORKFLOW_TOOLS.get(params.name, {}).items():
                    backend = backends[role]
                    missing = [name for name in required if not backend.supports(name)]
                    if missing:
                        return tool_result({
                            "error": f"{role} workflow tools unavailable", "backend": role,
                            "stage": backend.stage, "missing_tools": missing,
                            "code": "tool_unavailable" if backend.available() else "backend_unavailable",
                        }, is_error=True)
                if params.name == VERIFY_LOGIC_TOOL.name:
                    return tool_result(await verify_logic_cases(backends["com"], arguments))
                if params.name == VERIFY_F5_TOOL.name:
                    return tool_result(await verify_f5_cases(backends["native"], arguments))
            except (ValidationError, ValueError) as error:
                return tool_result({"error": str(error), "code": "invalid_arguments"}, is_error=True)
            if params.name not in routes:
                return tool_result({"error": f"Unknown tool: {params.name}"}, is_error=True)
            backend, upstream = routes[params.name]
            if not backend.available():
                return tool_result({
                    "error": f"{backend.name} backend unavailable ({backend.stage})",
                    "code": "backend_unavailable", "backend": backend.name, "stage": backend.stage,
                }, is_error=True)
            if params.name not in tools:
                return tool_result({
                    "error": f"{backend.name} backend does not offer {upstream}",
                    "code": "tool_unavailable", "backend": backend.name, "stage": backend.stage,
                }, is_error=True)
            try:
                with CancelScope(shield=True):
                    return await backend.call_tool(upstream, params.arguments, read_timeout_seconds=600)
            except (RuntimeError, MCPError, TimeoutError) as error:
                code = "backend_call_failed" if backend.available() else "backend_unavailable"
                return tool_result({
                    "error": str(error), "backend": backend.name, "stage": backend.stage, "code": code,
                }, is_error=True)

        def input_schema(name):
            tool = builtins.get(name) or tools.get(name)
            return tool.input_schema if tool is not None else None

        try:
            release = version("multisim-unified-mcp")
        except PackageNotFoundError:
            # Allow running the source tree directly with PYTHONPATH=src.
            release = tomllib.loads((Path(__file__).resolve().parents[2] / "pyproject.toml").read_text("utf8"))["project"]["version"]
        server = Server(
            "multisim-mcp",
            version=release,
            instructions=(
                "Respect requested parts and method. Use Native on one temporary copy. Inspect full native_export_image "
                "before layout and delivery. Route signals left to right, supplies above, ground below where practical. "
                "Align pins, use orthogonal runs and real junctions. Verify nets separately from layout. "
                "Simulate the saved design after electrical changes. Save one final copy and discard only task drafts. "
                "Disconnect COM before Native edits."
            ),
            on_list_tools=list_tools,
            on_call_tool=call_tool,
            get_tool_input_schema=input_schema,
        )

        async with stdio_server() as (reader, writer):
            scheduler = asyncio.create_task(queue.run())
            try:
                await server.run(reader, writer, server.create_initialization_options())
            finally:
                scheduler.cancel()
                await asyncio.gather(scheduler, return_exceptions=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unified local MCP for NI Multisim")
    parser.add_argument("--config", type=Path, required=True, help="Backend configuration TOML")
    parser.add_argument("--doctor", action="store_true", help="Print path-free installation diagnostics")
    args = parser.parse_args()
    try:
        with args.config.open("rb") as file:
            config = tomllib.load(file)
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        if args.doctor:
            print(json.dumps({"ok": False, "reason": "configuration_unreadable_or_invalid"}))
            raise SystemExit(1)
        parser.error("Could not read the backend configuration TOML")

    if args.doctor:
        from .doctor import diagnose

        report = asyncio.run(diagnose(configured_backends(config)))
        print(json.dumps(report, indent=2))
        raise SystemExit(0 if report["ok"] else 1)
    asyncio.run(serve(configured_backends(config)))
