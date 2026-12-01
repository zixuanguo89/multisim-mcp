"""Capture a real Multisim instrument dialog and its visible readout."""

from base64 import b64encode
from io import BytesIO
from pathlib import Path
import re


def capture_panel(pid, component_ref, output_path=None, overwrite=False):
    import win32gui
    import win32process
    from PIL import ImageGrab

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
        raise ValueError("Open one front panel matching the instrument reference in the active editor")
    hwnd, title = candidates[0]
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
