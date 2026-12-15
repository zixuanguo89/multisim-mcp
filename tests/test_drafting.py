"""Regression coverage for drawing quality and compact views."""
from itertools import combinations
from random import Random
from unittest import TestCase

from multisim_unified_mcp.drafting import compact_plan, drawing_review, stage_moves
from multisim_unified_mcp.snapshots import CircuitViews
from multisim_unified_mcp.wiring import (
    contacts, nearby_pairs, parallel_crowding, wire_networks, terminal_groups,
)


def segment(i, path):
    points = [dict(x=x, y=y) for x,y in path]
    return dict(id=str(i), points=points,
                source=dict(id=f"S{i}", ref="A", pin=str(i), **points[0]),
                target=dict(id=f"T{i}", ref="B", pin=str(i), **points[-1]))


class DrawingTests(TestCase):
    def test_grid_matches_exhaustive_including_negative_and_long_paths(self):
        rng = Random(42)
        paths = []
        for i in range(100):
            x, y, u, v = (9*rng.randrange(-50, 50) for _ in range(4))
            path = [(x,y), (x,v), (u,v)]
            if not i:
                path = [(-90000,0), (90000,0)]
            paths.append((segment(i,path),path))
        def matches(pairs):
            return [(a["id"], b["id"]) for (a,p),(b,q) in pairs
                    if contacts(p,a,[(b,q)]) or parallel_crowding(p,q)]
        self.assertEqual(matches(nearby_pairs(paths,18)), matches(combinations(paths,2)))

    def test_join_networks_preserves_components(self):
        wires = [segment(i, [(0,0),(9,0)]) for i in range(4)]
        for i in (0,2,1):
            wires[i]["target"] = wires[i+1]["source"]
        self.assertEqual(len(wire_networks(wires)["S0"]), 5)
        self.assertEqual(len(terminal_groups(wires)), 1)

    def test_advisories(self):
        w = segment(1, [(0,0),(36,0),(36,9),(72,9)])
        w["target"]["ref"] = None
        result = drawing_review([w], [(("2","3"), {(81,9),(99,9)})])
        self.assertEqual([a["kind"] for a in result["advisories"]],
                         ["short_dogleg","crossing_near_junction"])
        self.assertEqual(result["metrics"]["bends"], 2)

    def test_align_both_inputs_without_moving_locked_ic(self):
        parts = {"B": dict(body_bounds=dict(left=180,right=225,top=0,bottom=144),pins=[{},{}])}
        wires = []
        for i, ref in enumerate(("P","Q")):
            y = 18+i*54
            parts[ref] = dict(body_bounds=dict(left=0,right=27,top=y-9,bottom=y+9),pins=[{}])
            w = segment(i, [(36+i*18,y),(162,y+18)])
            w["source"]["ref"] = ref
            wires.append(w)
        plans = list(stage_moves(parts,wires,{"P","Q"}))
        self.assertEqual(plans[-1]["moves"], {"P":(0,18),"Q":(-18,18)})
        self.assertEqual(list(stage_moves(parts,wires,set())), [])

    def test_compact_plan_retains_applicable_candidate(self):
        candidates = [dict(name=str(i)) for i in range(8)]
        candidates[-1]["plan_id"] = "abc"
        result = compact_plan(dict(candidates=candidates, recommended="7", ranked=["7"]))
        self.assertEqual(result["candidates"], [candidates[-1]])
        self.assertEqual(result["omitted_candidates"], 7)

    def test_delta_and_expiry(self):
        views = CircuitViews()
        def read(i, **opts):
            return views.read(dict(components=[dict(id="a",ref="R1",x=i)],wires=[]), **opts)
        revision = read(0)["revision"]
        self.assertEqual(read(0,since=revision)["components"], [])
        self.assertEqual(read(1,since=revision)["components"][0]["x"],1)
        self.assertEqual(views.read(dict(components=[]),since=revision)["removed"]["components"],["a"])
        for i in range(10):
            read(i)
        with self.assertRaises(ValueError):
            read(100,since=revision)
