"""Calculations and plots for native Multisim waveforms."""

from __future__ import annotations

from base64 import b64encode
from io import BytesIO
import math
from pathlib import Path
import re


_NUMBER = re.compile(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)([a-zµμ]*)", re.I)
_PREFIXES = {"": 1, "t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3,
             "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}


def parameter_readback(result):
    """Report a literal expression's effective value while retaining the native slot."""
    if isinstance(result, list):
        return [parameter_readback(item) for item in result]
    if not isinstance(result, dict):
        return result
    result = {key: parameter_readback(value) for key, value in result.items()}
    if not {"index", "value", "expression"} <= result.keys():
        return result
    stored = result["value"]
    expression = result["expression"]
    if not isinstance(expression, str) or not expression.strip():
        return result
    match = _NUMBER.fullmatch(expression.strip().replace("Ω", ""))
    if match is not None:
        number, suffix = match.groups()
        suffix = suffix.lower()
        if suffix not in _PREFIXES:
            unit = str(result.get("unit", "")).casefold()
            if unit and suffix.endswith(unit):
                suffix = suffix[:-len(unit)]
        if suffix in _PREFIXES:
            value = float(number) * _PREFIXES[suffix]
            if math.isfinite(value):
                if value != stored:
                    result.update(value=value, stored_value=stored, value_source="literal_expression")
                return result
    result.update(value_source="unresolved_expression")
    return result


def response_vectors(frequencies, signals, references):
    if len(frequencies) < 2 or any(f <= 0 for f in frequencies):
        raise ValueError("AC measurements need at least two positive frequencies")
    if any(b <= a for a, b in zip(frequencies, frequencies[1:])):
        raise ValueError("The AC frequency axis must be strictly increasing")
    if any(r == 0 for r in references):
        raise ValueError("The reference signal is zero within the requested range")
    ratio = [a / b for a, b in zip(signals, references, strict=True)]
    gains = [20 * math.log10(abs(value)) if value else None for value in ratio]
    phases = []
    for value in ratio:
        angle = math.degrees(math.atan2(value.imag, value.real))
        if phases:
            angle = phases[-1] + math.remainder(angle - phases[-1], 360)
        phases.append(angle)
    return gains, phases


def bandwidth(frequencies, gains, drop_db=3.0):
    if not math.isfinite(drop_db) or drop_db <= 0:
        raise ValueError("drop_db must be finite and positive")
    finite = [index for index, gain in enumerate(gains) if gain is not None]
    if not finite:
        raise ValueError("The response is zero at every measured frequency")
    peak = max(finite, key=gains.__getitem__)
    target = gains[peak] - drop_db

    def crossing(indices):
        for index, neighbor in indices:
            gain = gains[neighbor]
            if gain is None or gain <= target:
                inside = gains[index]
                fraction = (1 - 10 ** ((target - inside) / 20) if gain is None
                            else (inside - target) / (inside - gain))
                a, b = math.log(frequencies[index]), math.log(frequencies[neighbor])
                return math.exp(a + (b - a) * fraction)
        return None

    lower = crossing((index, index - 1) for index in range(peak, 0, -1))
    upper = crossing((index, index + 1) for index in range(peak, len(gains) - 1))
    return {
        "peak_hz": frequencies[peak], "peak_gain_db": gains[peak], "threshold_db": target,
        "lower_cutoff_hz": lower, "upper_cutoff_hz": upper,
        "bandwidth_hz": upper - lower if lower is not None and upper is not None else None,
    }


def edge_time(times, values, direction, initial=None, final=None):
    if len(times) < 2:
        raise ValueError("Edge measurement needs at least two samples")
    initial = values[0] if initial is None else initial
    final = values[-1] if final is None else final
    sign = 1 if direction == "rise" else -1
    excursion = sign * (final - initial)
    if not math.isfinite(excursion) or excursion <= 0:
        raise ValueError("Initial and final levels must describe the requested edge")
    low, high = excursion * 0.1, excursion * 0.9
    start = None
    for a, b, raw_u, raw_v in zip(times, times[1:], values, values[1:]):
        u, v = sign * (raw_u - initial), sign * (raw_v - initial)
        if u < low <= v:
            start = a + (b - a) * (low - u) / (v - u)
        elif v < low:
            start = None
        if start is not None and u < high <= v:
            end = a + (b - a) * (high - u) / (v - u)
            return {"direction": direction, "time_s": end - start, "start_s": start, "end_s": end,
                    "initial": initial, "final": final}
    raise ValueError("The selected window does not contain both 10% and 90% crossings")


def waveform_plot(axis, traces, x_label, *, log_axis=False, output_path=None, overwrite=False):
    from PIL import Image, ImageDraw

    if len(axis) < 2 or min(axis) == max(axis):
        raise ValueError("Plotting requires a nonzero axis range")
    if log_axis:
        if any(value <= 0 for value in axis):
            raise ValueError("A logarithmic axis requires positive values")
        axis = [math.log10(value) for value in axis]
    width, panel_height = 960, 280
    image = Image.new("RGB", (width, panel_height * len(traces)), "white")
    draw = ImageDraw.Draw(image)
    left, right = 95, width - 30
    x0, x1 = min(axis), max(axis)
    for panel, (label, samples) in enumerate(traces):
        top, bottom = panel * panel_height + 28, (panel + 1) * panel_height - 50
        valid = [value for value in samples if value is not None]
        if not valid:
            raise ValueError(f"No finite values to plot for {label}")
        y0, y1 = min(valid), max(valid)
        if y0 == y1:
            margin = max(abs(y0) * 0.05, 1e-12)
            y0, y1 = y0 - margin, y1 + margin
        draw.text((left, top - 21), label, fill="#17283b")
        for tick in range(6):
            proportion = tick / 5
            x = left + (right - left) * proportion
            y = bottom - (bottom - top) * proportion
            frequency = x0 + (x1 - x0) * proportion
            draw.line((x, top, x, bottom), fill="#dce5ed")
            draw.line((left, y, right, y), fill="#dce5ed")
            draw.text((x, bottom + 10), f"{10 ** frequency if log_axis else frequency:.4g}",
                      fill="#34506b", anchor="mt")
            draw.text((left - 8, y), f"{y0 + (y1 - y0) * proportion:.4g}", fill="#34506b", anchor="rm")
        draw.text(((left + right) / 2, bottom + 31), x_label, fill="#17283b", anchor="mt")
        previous = None
        for x, value in zip(axis, samples, strict=True):
            if value is None:
                previous = None
                continue
            point = (left + (right - left) * (x - x0) / (x1 - x0),
                     bottom - (bottom - top) * (value - y0) / (y1 - y0))
            if previous is not None:
                draw.line((*previous, *point), fill="#116798", width=3)
            previous = point
    if output_path is None:
        memory = BytesIO()
        image.save(memory, format="PNG")
        return b64encode(memory.getvalue()).decode("ascii")
    path = Path(output_path)
    if not path.is_absolute() or path.suffix.lower() != ".png":
        raise ValueError("output_path must be an absolute .png path")
    with path.open("wb" if overwrite else "xb") as output:
        image.save(output, format="PNG")
    return str(path)
