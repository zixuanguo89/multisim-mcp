"""Optional extension shared by the gateway and the worker interpreters."""
import os
import sys

kernel = None
if not os.getenv("MULTISIM_DISABLE_RUST"):
    try:
        if sys.maxsize > 2**32:
            from .win64 import _geometry as kernel
        else:
            from .win32 import _geometry as kernel
    except ImportError:
        if os.getenv("MULTISIM_REQUIRE_RUST"):
            raise


def overlap_pairs(boxes):
    if kernel:
        return kernel.box_pairs(boxes)
    pairs = []
    for i, (l, t, r, b) in enumerate(boxes):
        for j, (x, y, u, v) in enumerate(boxes[i+1:], i+1):
            dx, dy = min(r, u) - max(l, x), min(b, v) - max(t, y)
            if dx > 0 and dy > 0:
                pairs.append((i, j, dx, dy))
    return pairs
