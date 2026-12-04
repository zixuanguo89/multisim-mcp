"""Capture a real Multisim instrument dialog and its visible readout."""

from base64 import b64encode
from io import BytesIO
from math import isfinite
from pathlib import Path
import re


def find_panel(pid, component_ref):
    import win32gui
    import win32process

    caption_suffix = re.compile(rf"[-–—:]\s*{re.escape(component_ref)}\s*$", re.IGNORECASE)
    candidates = []

    def collect(hwnd, _):
        if (win32process.GetWindowThreadProcessId(hwnd)[1] == pid
                and win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd) == "#32770"):
            title = win32gui.GetWindowText(hwnd)
            if caption_suffix.search(title):
                candidates.append((hwnd, title))

    win32gui.EnumWindows(collect, None)
    if len(candidates) != 1:
        raise ValueError("Expected one open front panel matching the instrument reference in the active editor")
    return candidates[0]


def capture_panel(pid, component_ref, output_path=None, overwrite=False):
    import win32gui
    from PIL import ImageGrab

    hwnd, title = find_panel(pid, component_ref)
    image = ImageGrab.grab(window=hwnd)
    if all(low == high for low, high in image.getextrema()):
        raise RuntimeError("The instrument dialog did not yield a rendered image")

    readout = []

    def read_text(control, _):
        if not win32gui.IsWindowVisible(control) or win32gui.GetClassName(control) != "Static":
            return
        if component_ref.upper().startswith("XSC") and win32gui.GetDlgCtrlID(control) != 10015:
            return
        value = win32gui.GetWindowText(control).strip()
        if value:
            readout.append(value)

    if component_ref.upper().startswith(("XSC", "XMM")):
        win32gui.EnumChildWindows(hwnd, read_text, None)
    details = {"title": title, "component_ref": component_ref, "readout": readout,
               "width": image.width, "height": image.height}
    if output_path is not None:
        path = Path(output_path)
        if not path.is_absolute() or path.suffix.lower() != ".png":
            raise ValueError("output_path must be an absolute .png path")
        with path.open("wb" if overwrite else "xb") as destination:
            image.save(destination, format="PNG")
        return {**details, "path": str(path)}, None
    stream = BytesIO()
    image.save(stream, format="PNG")
    return details, b64encode(stream.getvalue()).decode("ascii")


_MULTIMETER_VALUE = re.compile(
    r"^\s*(?P<number>[+-]?\s*(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[Ee][+-]?\d+)?)"
    r"\s*(?P<prefix>[pnuµμmkKMGT]?)\s*(?P<unit>V|A|Ω|Ohms?|欧姆|dB)\s*$",
    re.IGNORECASE,
)
_PREFIX_SCALE = {"": 1, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6,
                 "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}


def parse_multimeter_value(text):
    match = _MULTIMETER_VALUE.fullmatch(text)
    if not match:
        return None
    number, prefix, unit = match.group("number", "prefix", "unit")
    unit = {"v": "V", "a": "A", "ω": "Ω", "ohm": "Ω", "ohms": "Ω", "欧姆": "Ω", "db": "dB"}[unit.casefold()]
    scale = _PREFIX_SCALE.get(prefix)
    if scale is None or unit == "dB" and prefix:
        return None
    value = float(number.replace(" ", "").replace(",", ".")) * scale
    if not isfinite(value):
        return None
    return {"text": text.strip(), "value": value, "unit": unit}


def read_multimeter_panel(pid, component_ref):
    import win32gui

    hwnd, title = find_panel(pid, component_ref)
    values = []
    readout = []

    def read_child(control, _):
        if win32gui.IsWindowVisible(control) and win32gui.GetClassName(control) == "Static":
            value = win32gui.GetWindowText(control).strip()
            if value:
                readout.append(value)
                parsed = parse_multimeter_value(value)
                if parsed:
                    values.append(parsed)

    win32gui.EnumChildWindows(hwnd, read_child, None)
    if len(values) > 1:
        raise RuntimeError("The multimeter panel returned multiple numeric readouts")
    return {"component_ref": component_ref, "title": title, "ready": bool(values),
            "measurement": values[0] if values else None, "readout": readout}
