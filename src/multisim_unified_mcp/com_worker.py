"""Expose the pinned COM backend's existing multi-output worker method."""

from pathlib import Path
from asyncio import Semaphore, to_thread
import sys

from multisim_mcp import server


if server.__version__ == "1.3.1":
    if __name__ == "__main__":
        sys.path.append(str(Path(__file__).resolve().parent.parent))

    from multisim_mcp.multisim_client import Ms14Codec
    from multisim_unified_mcp.lab_instruments import (
        configure_ac_indicators as configure_ac_indicator_file, configure_instrument, list_instruments,
    )
    from multisim_unified_mcp.lab_files import StagedCodec, decode_ms14, encode_ms14
    from multisim_unified_mcp import component_placement, ms14_ops, schematic_beautifier
    from multisim_mcp.job_engine import output_lease

    codec = StagedCodec(Ms14Codec())
    offline_slots = Semaphore(4)
    offline_tool = super(type(server.mcp), server.mcp).tool
    for name in ("list_component_positions", "set_component_positions"):
        server.mcp.remove_tool(name)

    async def offline(function, *args, **kwargs):
        async with offline_slots:
            return await to_thread(function, *args, **kwargs)

    def edit_copy(function, source, output, **options):
        destination = Path(output).expanduser()
        if not destination.is_absolute() or destination.suffix.lower() != ".ms14":
            raise ValueError("Use an absolute output .ms14 path")
        destination = destination.resolve()
        if destination == Path(source).resolve():
            raise ValueError("Use a separate output file")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with output_lease(str(destination), "offline-edit"):
            return function(source, output_ms14=str(destination), codec=codec, **options)

    @server.mcp.tool()
    def run_transient_outputs(
        output_names: list[str], sample_rate: float, num_samples: int, duration: float,
        timeout: float = 30.0, max_points: int = 2000,
    ) -> dict:
        """Collect all requested output channels from one upstream transient run."""
        return server.client.run_transient_outputs(
            output_names, sample_rate, num_samples, duration, timeout, max_points,
        )

    @server.mcp.tool(com_serialized=False)
    def list_lab_instruments(source_path: str) -> dict:
        """Read saved function-generator, oscilloscope and multimeter panel settings from an absolute .ms14 path."""
        return list_instruments(codec, source_path)

    @server.mcp.tool(com_serialized=False)
    def configure_lab_instrument(
        source_path: str, output_path: str, component_ref: str, settings: dict[str, str | int | float | bool | None],
    ) -> dict:
        """Write settings on an existing instrument to a new .ms14 file. Use list_lab_instruments for field names and current values. Save changes in Multisim first and open the resulting copy to use its panel settings."""
        return configure_instrument(codec, source_path, output_path, component_ref, settings)

    @offline_tool()
    async def decode_ms14_file(source_path: str, output_xml: str | None = None,
                         overwrite: bool = False) -> dict:
        """Decode a saved .ms14 design to XML without opening Multisim."""
        return await offline(decode_ms14, codec, source_path, output_xml, overwrite)

    @offline_tool()
    async def encode_ms14_file(source_xml: str, output_path: str, overwrite: bool = False) -> dict:
        """Encode XML to a new .ms14 file without opening Multisim."""
        return await offline(encode_ms14, codec, source_xml, output_path, overwrite)

    @offline_tool()
    async def configure_ac_indicators(source_path: str, output_path: str, component_refs: list[str]) -> dict:
        """Set saved schematic voltmeter and ammeter indicators to AC in a new copy."""
        return await offline(configure_ac_indicator_file, codec, source_path, output_path, component_refs)

    @offline_tool()
    async def list_component_positions(ms14_path: str) -> dict:
        """Read saved component locations without opening the editor."""
        return await offline(component_placement.list_component_positions, ms14_path, codec=codec)

    @offline_tool()
    async def set_component_positions(ms14_path: str, output_ms14: str, positions: dict,
                                      mode: str = "absolute", anchor: str = "origin") -> dict:
        """Move parts and reroute their wires in a separate saved project."""
        return await offline(edit_copy, component_placement.set_component_positions,
                             ms14_path, output_ms14, positions=positions, mode=mode, anchor=anchor)

    @offline_tool()
    async def update_component_params(ms14_path: str, output_ms14: str, updates: dict) -> dict:
        """Apply supported RLC and source parameter updates to a separate project."""
        return await offline(edit_copy, ms14_ops.update_component_params,
                             ms14_path, output_ms14, updates=updates)

    @offline_tool()
    async def beautify_schematic(ms14_path: str, output_ms14: str, mode: str = "full",
                                 split_gnd: bool = True) -> dict:
        """Lay out or reroute a copy of a saved schematic offline."""
        return await offline(edit_copy, schematic_beautifier.beautify_schematic,
                             ms14_path, output_ms14, mode=mode, split_gnd=split_gnd)

    @offline_tool()
    async def export_ms14_spice(ms14_path: str, output_spice: str | None = None) -> dict:
        """Extract supported components and SPICE netlist from a saved project."""
        if output_spice is not None and Path(output_spice).exists():
            raise FileExistsError(output_spice)
        return await offline(ms14_ops.export_ms14_spice, ms14_path, output_spice, codec=codec)

    def simulate_project(ms14_path, commands, output_dir, timeout, max_points):
        exported = ms14_ops.export_ms14_spice(ms14_path, codec=codec)
        return server.run_spice_netlist(exported["netlist"], commands, output_dir=output_dir,
                                       timeout=timeout, max_points=max_points, backend="ngspice")

    @offline_tool()
    async def simulate_ms14(ms14_path: str, commands: str, output_dir: str,
                            timeout: float = 30, max_points: int = 2000) -> dict:
        """Simulate a saved project with ngspice using the validated SPICE command interface."""
        return await offline(simulate_project, ms14_path, commands, output_dir, timeout, max_points)


if __name__ == "__main__":
    server.main()
