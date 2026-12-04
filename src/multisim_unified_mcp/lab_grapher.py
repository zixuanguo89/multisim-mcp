"""Run the saved Multisim analysis and export a real Grapher plot."""

from base64 import b64encode
from io import BytesIO
import math
from pathlib import Path
from time import monotonic, sleep


_GRAPHER_TAB = 10001
_GRAPHER_TOOLBAR = 59392
_SHOW_CURSORS = 21
_SELECT_CURSOR = (42, 43)
_SET_CURSOR_X = 1054
_CURSOR_VALUE_EDIT = 10034
_STOPPED = 0
_PLOT_GROUP = 0x300


def grapher_outputs(fields, outputs=None):
    """Use the same saved signal flags as Multisim's Output tab."""
    values = {tuple(field["path"]): field["value"] for field in fields}
    nodes = []
    for path, name in values.items():
        if path[:2] != ("NODES", "Nodes") or path[-1] != "NAME":
            continue
        group_path = (*path[:-1], "GROUP")
        group = values.get(group_path)
        if not isinstance(group, int):
            continue
        label = f"V({name[1:]})" if name.startswith("$") else name
        nodes.append((label, name, group_path, group))
    if outputs is None:
        return [{"signal": label, "native_name": name, "selected": bool(group & _PLOT_GROUP)}
                for label, name, _, group in nodes]
    if not outputs:
        raise ValueError("Select at least one Grapher output")
    selected = set()
    for output in outputs:
        matches = [path for label, name, path, _ in nodes if output.casefold() in
                   (label.casefold(), name.casefold())]
        if len(matches) != 1 or matches[0] in selected:
            raise ValueError(f"Expected one unique Grapher output matching {output!r}")
        selected.add(matches[0])
    return [{"path": list(path), "value": updated}
            for _, _, path, group in nodes
            if (updated := (group & ~_PLOT_GROUP) | (_PLOT_GROUP if path in selected else 0)) != group]


def grapher_window(pid):
    import win32gui as gui
    import win32process

    windows = []

    def collect(hwnd, _):
        if not gui.IsWindowVisible(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
            return
        if (gui.GetClassName(hwnd) != "#32770" or
                gui.GetWindowText(hwnd).casefold() not in {"grapher view", "图示仪视图"}):
            return
        tabs = gui.GetDlgItem(hwnd, _GRAPHER_TAB)
        if tabs and gui.GetClassName(tabs) == "SysTabControl32":
            windows.append((hwnd, tabs))

    gui.EnumWindows(collect, None)
    if len(windows) > 1:
        raise RuntimeError("More than one Grapher window matches this Multisim editor")
    return windows[0] if windows else None


def grapher_page(window):
    import win32gui as gui

    _, tabs = window
    return (gui.SendMessage(tabs, 0x1304, 0, 0),  # TCM_GETITEMCOUNT
            gui.SendMessage(tabs, 0x130B, 0, 0))  # TCM_GETCURSEL


def set_grapher_cursors(pid, visible):
    """Invoke the checked Show Cursors command on the verified native toolbar."""
    import win32gui as gui

    window = grapher_window(pid)
    if window is None:
        raise RuntimeError("Run a native Grapher analysis before showing cursors")
    hwnd, _ = window
    toolbar = gui.GetDlgItem(hwnd, _GRAPHER_TOOLBAR)
    if not toolbar or gui.GetClassName(toolbar) != "ToolbarWindow32":
        raise RuntimeError("The native Grapher toolbar could not be identified")
    # TB_GETSTATE uses only scalar arguments across the process boundary.
    def state():
        flags = gui.SendMessage(toolbar, 0x412, _SHOW_CURSORS, 0)
        if not 0 <= flags < 256:
            raise RuntimeError("The Grapher Show Cursors command is unavailable")
        return flags

    previous = state()
    if bool(previous & 1) != visible:
        if not previous & 4:
            raise RuntimeError("Select an analog trace in Grapher before showing cursors")
        gui.PostMessage(hwnd, 0x111, _SHOW_CURSORS, 0)
        deadline = monotonic() + 2
        while bool(state() & 1) != visible:
            if monotonic() >= deadline:
                raise RuntimeError("Grapher did not confirm the requested cursor visibility")
            sleep(0.05)
    return {"visible": visible, "page_index": grapher_page(window)[1]}


def position_grapher_cursors(pid, positions):
    """Set both X positions through Grapher's real Set X value dialog."""
    import win32gui as gui
    import win32process

    if not all(math.isfinite(value) for value in positions):
        raise ValueError("Both cursor positions must be finite")
    result = set_grapher_cursors(pid, True)
    hwnd, _ = grapher_window(pid)
    for index, (command, position) in enumerate(zip(_SELECT_CURSOR, positions, strict=True), 1):
        if not gui.IsWindowEnabled(hwnd):
            raise RuntimeError("Close the active Grapher dialog before changing cursor positions")
        gui.PostMessage(hwnd, 0x111, command, 0)
        gui.PostMessage(hwnd, 0x111, _SET_CURSOR_X, 0)
        matches = []

        def collect(candidate, _):
            if (gui.IsWindowVisible(candidate) and gui.GetClassName(candidate) == "#32770"
                    and win32process.GetWindowThreadProcessId(candidate)[1] == pid
                    and f"Crosshair_{index}" in gui.GetWindowText(candidate)):
                edit = gui.GetDlgItem(candidate, _CURSOR_VALUE_EDIT)
                if edit and gui.GetClassName(edit) == "Edit" and gui.GetDlgItem(candidate, 1):
                    matches.append((candidate, edit))

        deadline = monotonic() + 3
        while not matches and monotonic() < deadline:
            gui.EnumWindows(collect, None)
            if not matches:
                sleep(0.05)
        if len(matches) != 1:
            raise RuntimeError(f"Grapher did not open the native Set X dialog for cursor {index}")
        dialog, edit = matches[0]
        try:
            gui.SendMessageTimeout(edit, 0x000C, 0, format(position, ".15g"), 2, 1000)
            gui.PostMessage(dialog, 0x111, 1, 0)
            deadline = monotonic() + 3
            while gui.IsWindow(dialog) and gui.IsWindowVisible(dialog):
                if monotonic() >= deadline:
                    raise RuntimeError(f"Grapher did not accept the X position for cursor {index}")
                sleep(0.05)
        finally:
            if gui.IsWindow(dialog) and gui.IsWindowVisible(dialog) and gui.IsWindowEnabled(dialog):
                gui.PostMessage(dialog, 0x111, 2, 0)
    return {**result, "requested_x": list(positions)}


def grapher_cursor_readout(pid, output_path=None, overwrite=False):
    """Capture the separate native Grapher cursor table."""
    import win32gui as gui
    import win32process
    from PIL import ImageGrab

    path = _output_path(output_path, overwrite)
    candidates = []

    def collect(hwnd, _):
        if (gui.IsWindowVisible(hwnd) and gui.GetClassName(hwnd).startswith("Afx:")
                and win32process.GetWindowThreadProcessId(hwnd)[1] == pid
                and gui.GetWindowText(hwnd).casefold() in {"cursor", "cursors", "光标"}):
            candidates.append(hwnd)

    gui.EnumWindows(collect, None)
    if len(candidates) != 1:
        raise RuntimeError("Show the native Grapher cursors and check that one cursor table is open")
    picture = ImageGrab.grab(window=candidates[0]).convert("RGB")
    if all(low == high for low, high in picture.getextrema()):
        raise RuntimeError("The native cursor table yielded an empty capture")
    info = {"source": "NI Multisim Grapher cursor table", "width": picture.width, "height": picture.height}
    if path is not None:
        with path.open("wb" if overwrite else "xb") as output:
            picture.save(output, format="PNG")
        return {**info, "path": str(path)}, None
    output = BytesIO()
    picture.save(output, format="PNG")
    return info, b64encode(output.getvalue()).decode("ascii")


def capture_grapher_png(window, region=None):
    from PIL import ImageGrab
    import win32gui as gui

    hwnd, tabs = window
    image = ImageGrab.grab(window=hwnd).convert("RGB")
    x, y, window_right, window_bottom = gui.GetWindowRect(hwnd)
    left, top, right, bottom = gui.GetWindowRect(tabs)
    width, height = window_right - x, window_bottom - y
    if width <= 0 or height <= 0:
        raise RuntimeError("The native Grapher window is minimized or has no drawable bounds")
    sx, sy = image.width / width, image.height / height
    # ImageGrab captures physical pixels. A non-DPI-aware worker receives
    # virtualized window rectangles from USER32 on scaled desktops.
    bounds = (max(0, round((left - x) * sx)), max(0, round((top - y) * sy)),
              min(image.width, round((right - x) * sx)), min(image.height, round((bottom - y) * sy)))
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
        raise RuntimeError("The selected Grapher page has no drawable bounds")
    page = image.crop(bounds)
    if all(low == high for low, high in page.getextrema()):
        raise RuntimeError("The Grapher window did not yield a rendered result")
    full_size = page.size
    if region is not None:
        left, top, right, bottom = region
        if not (0 <= left < right <= page.width and 0 <= top < bottom <= page.height):
            raise ValueError("region must be [left, top, right, bottom] inside the original Grapher image")
        page = page.crop(region)
    stream = BytesIO()
    page.save(stream, format="PNG")
    return stream.getvalue(), page.size, full_size


def _output_path(output_path, overwrite):
    if output_path is None:
        return None
    path = Path(output_path)
    if not path.is_absolute() or path.suffix.lower() != ".png":
        raise ValueError("output_path must be an absolute .png path")
    if not path.parent.is_dir():
        raise ValueError("The output directory must exist")
    if path.exists() and not overwrite:
        raise FileExistsError(path)
    return path


def grapher_image(pid, output_path=None, overwrite=False, region=None):
    path = _output_path(output_path, overwrite)
    window = grapher_window(pid)
    if window is None:
        raise RuntimeError("No Grapher result window is open in the active Multisim editor")
    count, selected = grapher_page(window)
    if not 0 <= selected < count:
        raise RuntimeError("The Grapher does not have a selected results page")
    png, (width, height), full_size = capture_grapher_png(window, region)
    info = {"source": "NI Multisim Grapher window", "pid": pid, "native_plot": True,
            "page_count": count, "page_index": selected, "width": width, "height": height}
    if region is not None:
        info.update(region=region, full_width=full_size[0], full_height=full_size[1])
    if path is None:
        return info, b64encode(png).decode("ascii")
    with path.open("wb" if overwrite else "xb") as output:
        output.write(png)
    return {**info, "path": str(path)}, None


def run_saved_grapher(host, analysis_type, timeout, output_path=None, overwrite=False):
    _output_path(output_path, overwrite)
    if not host.owned:
        raise RuntimeError("Open a working copy in a dedicated Native editor before running Grapher")
    if host.interactive_status()["state_name"] in ("running", "paused"):
        raise RuntimeError("Stop the active simulation before running another analysis")
    settings = host.simulation_settings("analysis", analysis_type)
    if not any(output["selected"] for output in grapher_outputs(settings["fields"])):
        raise ValueError("Select at least one named output for the saved analysis")
    pid = host.process.pid
    previous_window = grapher_window(pid)
    previous_page = grapher_page(previous_window) if previous_window else None
    started = host.call("labGrapherStart", {"analysis_type": analysis_type})
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        status = host.call("simulationInfo")
        if status["error_count"]:
            raise RuntimeError(status.get("error_text") or "Native Grapher analysis failed")
        window = grapher_window(pid)
        if (status["state"] == _STOPPED and window and
                (window != previous_window or grapher_page(window) != previous_page)):
            result, image = grapher_image(pid, output_path, overwrite)
            return {**result, "analysis_type": analysis_type, "analysis_id": started["analysis_id"],
                    "settings_revision": settings["revision"]}, image
        sleep(0.08)
    if host.interactive_status()["state_name"] in ("running", "paused"):
        host.control_interactive("stop")
    raise TimeoutError("No completed native Grapher result was observed before the deadline")
