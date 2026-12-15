"""Differential tests for the Rust kernels and their Python fallback."""
import random
import unittest
from unittest.mock import patch

from multisim_unified_mcp import geometry, wiring


class GeometryTest(unittest.TestCase):
    def test_overlap_excludes_touch(self):
        boxes = [(0, 0, 5, 5), (5, 0, 9, 5), (4, 1, 6, 3)]
        self.assertEqual(geometry.overlap_pairs(boxes), [(0, 2, 1, 2), (1, 2, 1, 2)])

    def test_contacts(self):
        def wire(i, path):
            return dict(id=i, source=dict(id=0, x=0, y=0),
                        target=dict(id=i+1, x=path[-1][0], y=path[-1][1]))

        paths = [[(0, 0), (90, 0)], [(0, 0), (0, 9), (81, 9)],
                 [(0, 0), (45, 0), (45, 90)], [(0, 0), (0, 90), (45, 90)]]
        others = [(wire(i, p), p) for i, p in enumerate(paths)]
        w = wire(10, paths[0])
        evaluate = wiring.contact_evaluator(w, others, {0, 1, 3})
        for path in paths + [[(-9, 9), (90, 9), (90, 0)], [(0, 0), (0, -9)]]:
            self.assertEqual(evaluate(path), (wiring.contacts(path, w, others),
                             sum(wiring.parallel_crowding(path, paths[i]) for i in (0, 1, 3))))

    @unittest.skipUnless(geometry.kernel, "optional extension")
    def test_random_routes(self):
        rng = random.Random(37)
        for _ in range(200):
            points = [(0, 0)]
            for i in range(rng.randrange(12)):
                x, y = points[-1]
                d = rng.randrange(-5, 6) * 9
                points.append((x+d, y) if i % 2 else (x, y+d))
            with patch.object(wiring, "kernel", None):
                expected = list(wiring.shifted_segments(points))
            self.assertEqual(list(wiring.shifted_segments(points)), expected)
            self.assertEqual(geometry.kernel.score(points), wiring.score(points))
            used = {0}
            edges = []
            while len(used) < len(points):
                _, u, v = min((abs(x-a)+abs(y-b), i, j)
                              for i, (x, y) in enumerate(points) if i in used
                              for j, (a, b) in enumerate(points) if j not in used)
                used.add(v)
                edges.append((u, v))
            self.assertEqual(geometry.kernel.mst(points), edges)
