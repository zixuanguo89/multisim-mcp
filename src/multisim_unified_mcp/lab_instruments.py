"""Read and prepare front-panel settings in saved Multisim projects."""

from dataclasses import dataclass
import math
from os import link
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET


@dataclass(frozen=True)
class Field:
    key: str
    kind: str = "number"
    low: float | None = None
    high: float | None = None
    strictly_positive: bool = False


_SHOW = Field("SHOW_WINDOW_STATUS", "bool")
_WAVES = {"sine": 0, "square": 1, "triangle": 2}
_FIELDS = {
    "XFG": {
        "waveform": Field("WAVE_MODE", "waveform"),
        "frequency_hz": Field("FREQUENCY_VALUE", strictly_positive=True),
        "amplitude_v": Field("AMPLITUDE_VALUE", low=0),
        "offset_v": Field("OFFSET_VALUE"),
        "duty_percent": Field("DEPUTY_CYCLE_VALUE", low=0, high=100),
        "rise_time_s": Field("RISETIMESETTING", strictly_positive=True),
        "show_panel": _SHOW,
    },
    "XSC": {
        "timebase_s_per_div": Field("TIMEBASE_SCALE_VALUE", strictly_positive=True),
        "timebase_position": Field("TIMEBASE_POSITION_VALUE"),
        "channel_a_v_per_div": Field("A_CHANNEL_SCALE_VALUE", strictly_positive=True),
        "channel_b_v_per_div": Field("B_CHANNEL_SCALE_VALUE", strictly_positive=True),
        "channel_a_position": Field("A_CHANNEL_POSITION_VALUE"),
        "channel_b_position": Field("B_CHANNEL_POSITION_VALUE"),
        "channel_a_coupling_code": Field("A_CHANNEL_MODE", "integer", 0, 2),
        "channel_b_coupling_code": Field("B_CHANNEL_MODE", "integer", 0, 2),
        "trigger_level_v": Field("TRIGGERBASE_TRIGGERLEVEL"),
        "trigger_source_code": Field("TRIGGERBASE_SOURCE_MODE", "integer", 0, 2),
        "trigger_edge_code": Field("TRIGGERBASE_TRIGGER_EDGE", "integer", 0, 1),
        "trigger_mode_code": Field("TRIGGERBASE_TRIGGER_MODE", "integer", 0, 3),
        "cursor_1_s": Field("CURRENTDISPLAYDATA_CURSORPOS_0", "cursor"),
        "cursor_2_s": Field("CURRENTDISPLAYDATA_CURSORPOS_1", "cursor"),
        "show_panel": _SHOW,
    },
    "XMM": {
        "measurement_mode_code": Field("MEASUREMENT_MODE", "integer", 0, 3),
        "signal_mode_code": Field("SIGNAL_MODE", "integer", 0, 1),
        "show_panel": _SHOW,
    },
}


def _project_path(value):
    path = Path(value).expanduser()
    if not path.is_absolute() or path.suffix.lower() != ".ms14":
        raise ValueError("Use an absolute .ms14 path")
    return path.resolve()


def _decode_xml(codec, path):
    xml = Path(codec.decode(str(path))["xml"])
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    return ET.ElementTree(ET.fromstring(xml.read_bytes().replace(b"\x00", b""), parser=parser))


def _panels(tree):
    for collection in tree.iter("InstrumentsData"):
        for node in collection.findall("CSourceSymbolCollectNode"):
            location = node.get("CompLongName", "").removeprefix("&ASC")
            ref = location.split("#", 1)[0]
            kind = ref[:3].upper()
            if kind not in _FIELDS:
                continue
            nodes = {}
            for element in node.findall("./InstrumentProperties/CDataElementMap/MapData/Element"):
                key = element.get("Key", "").removeprefix("&ASCNI_EWB_")
                prop = element.find("CDataElement")
                if key in nodes:
                    raise ValueError(f"{location} contains duplicate instrument property {key}")
                if prop is not None and "Data" in prop.attrib:
                    nodes[key] = prop
            yield location, ref, kind, nodes


def _read_value(field, value):
    if field.kind == "waveform":
        return next((name for name, code in _WAVES.items() if str(code) == value), value)
    if field.kind == "bool":
        return value == "1"
    if field.kind == "integer":
        return int(value)
    number = float(value)
    return None if field.kind == "cursor" and number <= -1e20 else number


def _prepare_value(name, field, value):
    if field.kind == "waveform":
        if not isinstance(value, str) or value.casefold() not in _WAVES:
            raise ValueError("waveform must be sine, square, or triangle")
        return str(_WAVES[value.casefold()])
    if field.kind == "bool":
        if not isinstance(value, bool):
            raise ValueError(f"{name} must be true or false")
        return str(int(value))
    if field.kind == "cursor" and value is None:
        return "-2e20"
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if field.kind == "integer" and not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if field.strictly_positive and value <= 0 or field.low is not None and value < field.low or field.high is not None and value > field.high:
        raise ValueError(f"{name} is outside its allowed range")
    if name == "duty_percent" and not 0 < value < 100:
        raise ValueError("duty_percent must be between 0 and 100")
    if field.kind == "cursor" and value <= -1e20:
        raise ValueError(f"{name} must be a time coordinate or null to hide the cursor")
    return str(value)


def _describe(panel):
    location, ref, kind, nodes = panel
    return {"location": location, "component_ref": ref, "kind": kind,
            "settings": {name: _read_value(field, nodes[field.key].attrib["Data"])
                         for name, field in _FIELDS[kind].items() if field.key in nodes}}


def list_instruments(codec, source_path):
    source = _project_path(source_path)
    with TemporaryDirectory(prefix="multisim-instrument-") as directory:
        copy = Path(directory) / "project.ms14"
        shutil.copy2(source, copy)
        tree = _decode_xml(codec, copy)
        return {"source_path": str(source), "instruments": [_describe(panel) for panel in _panels(tree)]}


def _select_panel(tree, selector):
    matches = [panel for panel in _panels(tree) if selector.casefold() in
               (panel[0].casefold(), panel[1].casefold())]
    if len(matches) != 1:
        raise ValueError("Expected one matching instrument. Use the full location when references repeat.")
    return matches[0]


def configure_instrument(codec, source_path, output_path, component_ref, settings):
    source, destination = _project_path(source_path), _project_path(output_path)
    if destination.exists():
        raise FileExistsError("Use a new output .ms14 path")
    if not settings:
        raise ValueError("Specify at least one front-panel setting")

    with TemporaryDirectory(prefix="multisim-instrument-", dir=destination.parent) as directory:
        workspace = Path(directory)
        original, staged, xml = workspace / "source.ms14", workspace / "configured.ms14", workspace / "configured.xml"
        shutil.copy2(source, original)
        tree = _decode_xml(codec, original)
        panel = _select_panel(tree, component_ref)
        before = _describe(panel)
        _, _, kind, nodes = panel
        for name, value in settings.items():
            field = _FIELDS[kind].get(name)
            if field is None or field.key not in nodes:
                raise ValueError(f"{name} is unavailable for instrument {component_ref}")
            nodes[field.key].set("Data", _prepare_value(name, field, value))
        tree.write(xml, encoding="utf-8", xml_declaration=True)
        codec.encode(str(xml), str(staged))
        after = _describe(_select_panel(_decode_xml(codec, staged), before["location"]))
        if after != _describe(panel):
            raise RuntimeError("Encoded Multisim instrument settings failed verification")
        # A Windows rename within the same volume refuses to replace an existing destination.
        staged.rename(destination)
    return {"output_path": str(destination), "before": before, "after": after}


def configure_ac_indicators(codec, source_path, output_path, component_refs):
    """Write the stock schematic indicators' numeric mode and display label."""
    from multisim_mcp.native_xml import parse_native_xml, write_native_xml

    source, destination = _project_path(source_path), _project_path(output_path)
    if destination.exists():
        raise FileExistsError("Use a new output .ms14 path")
    refs = [ref.strip().casefold() for ref in component_refs]
    if not refs or not all(refs) or len(set(refs)) != len(refs):
        raise ValueError("Provide distinct indicator references")

    def select(tree, ref):
        matches = [component for component in tree.iter("CiComponent")
                   if component.get("LocalName", "").removeprefix("&ASC").casefold() == ref]
        if len(matches) != 1:
            raise ValueError(f"Expected one saved component named {ref}")
        attrs = matches[0].find("Attributes")
        library = attrs.findall("./Item/CiaCollString/strings/Item")
        if not library or library[0].get("Value") not in {"&ASCVOLTMETER", "&ASCAMMETER"}:
            raise ValueError(f"{ref} must be a stock VOLTMETER or AMMETER")
        parameters = attrs.find("./Item/CiaParamList")
        values = parameters.findall("./doubles/Item")
        labels = parameters.findall("./strings/Item")
        if len(values) != 3 or len(labels) != 2 or labels[1].get("Value") not in {"&ASCDC", "&ASCAC"}:
            raise ValueError(f"Unsupported native indicator record for {ref}")
        return values[2], labels[1]

    with TemporaryDirectory(prefix="multisim-ac-indicators-", dir=destination.parent) as directory:
        root = Path(directory)
        original, staged, xml = root / "source.ms14", root / "configured.ms14", root / "configured.xml"
        shutil.copy2(source, original)
        tree = parse_native_xml(codec.decode(str(original))["xml"])
        for ref in refs:
            mode, label = select(tree, ref)
            mode.set("Value", "1")
            label.set("Value", "&ASCAC")
        write_native_xml(tree, xml)
        codec.encode(str(xml), str(staged))
        readback = parse_native_xml(codec.decode(str(staged))["xml"])
        for ref in refs:
            mode, label = select(readback, ref)
            if float(mode.get("Value")) != 1 or label.get("Value") != "&ASCAC":
                raise RuntimeError(f"AC indicator settings failed verification for {ref}")
        before_templates = [item.get("String") for item in tree.iter("CiaSpiceTmpltExprt")]
        after_templates = [item.get("String") for item in readback.iter("CiaSpiceTmpltExprt")]
        if before_templates != after_templates:
            raise RuntimeError("The encoded project changed saved SPICE templates")
        link(staged, destination)
    return {"output_path": str(destination), "component_refs": component_refs, "mode": "AC"}
