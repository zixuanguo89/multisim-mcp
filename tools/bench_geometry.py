"""Run with PYTHONPATH=src. Measure a contact search, including scene construction."""
from statistics import median
from timeit import repeat
from unittest.mock import patch

from multisim_unified_mcp import wiring


def track(i, x):
    return (dict(id=i, source=dict(id=2*i, x=x, y=0), target=dict(id=2*i+1, x=x, y=180)),
            [(x, 0), (x, 180)])


def main():
    if not wiring.kernel:
        raise SystemExit("Build the extension first.")
    wire, _ = track(0, 0)
    others = [track(i, i*9) for i in range(1, 201)]
    distinct = set(range(1, 201))
    candidates = [[(0, 0), (0, y), (450, y), (450, 180)] for y in range(9, 180, 9)]

    def search():
        evaluate = wiring.contact_evaluator(wire, others, distinct)
        return [evaluate(path) for path in candidates]

    rust = search()
    times = []
    for kernel in (None, wiring.kernel):
        with patch.object(wiring, 'kernel', kernel):
            assert search() == rust
            times.append(median(repeat(search, number=5, repeat=5)) * 200)
    print(f"Python {times[0]:.3f} ms, Rust {times[1]:.3f} ms, {times[0]/times[1]:.2f}x")


if __name__ == "__main__":
    main()
