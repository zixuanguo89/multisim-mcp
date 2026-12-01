"""Expose the pinned COM backend's existing multi-output worker method."""

from pathlib import Path
import sys

from multisim_mcp import server


if server.__version__ == "1.3.1":
    if __name__ == "__main__":
        sys.path.append(str(Path(__file__).resolve().parent.parent))

    from multisim_mcp.multisim_client import Ms14Codec
    from multisim_unified_mcp.lab_instruments import configure_instrument, list_instruments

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
        return list_instruments(Ms14Codec(), source_path)

    @server.mcp.tool(com_serialized=False)
    def configure_lab_instrument(
        source_path: str, output_path: str, component_ref: str, settings: dict[str, str | int | float | bool | None],
    ) -> dict:
        """Write settings on an existing instrument to a new .ms14 file. Use list_lab_instruments for field names and current values. Save changes in Multisim first and open the resulting copy to use its panel settings."""
        return configure_instrument(Ms14Codec(), source_path, output_path, component_ref, settings)


if __name__ == "__main__":
    server.main()
