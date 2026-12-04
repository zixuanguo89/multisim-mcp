import unittest

from multisim_unified_mcp.prewire_layout import clear_route_labels, nearby_terminal_pairs
from multisim_unified_mcp.schematic_verification import verify_schematic_nets


def part(ref, ident, **nets):
    return {
        "ref": ref, "id": ident,
        "pins": [{"name": name, "id": f"{ident}/{name}", "net": net} for name, net in nets.items()],
    }


class SchematicVerificationTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {"components": [
            part("U1", "amp", OUT="7", VS="3"),
            part("R1", "resistor", **{"1": "7", "2": "0"}),
            part("V1", "battery", **{"1": "3", "2": "0"}),
        ]}
        self.expected = {
            "output": [("u1", "out"), ("R1", "1")],
            "power": [("U1", "VS"), ("V1", "1")],
            "ground": [("R1", "2"), ("V1", "2")],
        }

    def test_reference_names_need_not_match_native_names(self):
        result = verify_schematic_nets(self.snapshot, self.expected)
        self.assertTrue(result["passed"])
        self.assertEqual(list(result["nets"]["output"]["actual_nets"]), ["7"])

    def test_finds_an_open_and_short_despite_valid_native_net_names(self):
        self.snapshot["components"][1]["pins"][0]["net"] = "3"
        result = verify_schematic_nets(self.snapshot, self.expected)
        self.assertFalse(result["passed"])
        self.assertEqual([issue["kind"] for issue in result["issues"]], ["split_net", "merged_nets"])

    def test_unknown_ambiguous_and_unconnected_pins(self):
        self.snapshot["components"].append(part("U1", "amp2", OUT=None))
        reference = {"output": [("U1", "OUT"), ("amp2", "OUT"), ("R1", "bad")]}
        result = verify_schematic_nets(self.snapshot, reference)
        self.assertEqual([issue["kind"] for issue in result["issues"]],
                         ["ambiguous_terminal", "unconnected_terminal", "unknown_terminal"])

    def test_strict_mode_reports_undeclared_net_members(self):
        self.snapshot["components"].append(part("R2", "extra", **{"1": "7"}))
        result = verify_schematic_nets(self.snapshot, self.expected)
        self.assertEqual(result["issues"][0]["kind"], "unexpected_terminals")
        self.assertTrue(verify_schematic_nets(self.snapshot, self.expected, strict=False)["passed"])

    def test_reference_cannot_assign_a_terminal_twice(self):
        self.expected["duplicate"] = [("amp", "OUT"), ("R2", "2")]
        with self.assertRaisesRegex(ValueError, "occurs more than once"):
            verify_schematic_nets(self.snapshot, self.expected)


class NearbyTreeTests(unittest.TestCase):
    def test_fanout_reuses_nearby_terminals(self):
        pins = [{"x": x, "y": 18} for x in (0, 180, 90, 270)]
        self.assertEqual(list(nearby_terminal_pairs(pins)),
                         [(pins[0], pins[2]), (pins[2], pins[1]), (pins[1], pins[3])])

    def test_label_only_adjustment_keeps_symbols_and_wires_fixed(self):
        bounds = {"left": 45, "right": 65, "top": 40, "bottom": 48}
        component = {"id": "amp", "ref": "U1",
                     "body_bounds": {"left": 15, "right": 35, "top": 35, "bottom": 55},
                     "labels": [{"id": "label", "kind": "reference", "text": "U1", "bounds": bounds}]}
        wires = [{"points": [{"x": 39, "y": 44}, {"x": 80, "y": 44}]}]
        drawing = {"components": [component], "wires": wires,
                   "page": {"bounds": {"left": 0, "right": 100, "top": 0, "bottom": 100}}}

        def crosses(a, b, box):
            return a["x"] < box["right"] and b["x"] > box["left"] and box["top"] <= a["y"] <= box["bottom"]

        def layout(_components, _wires):
            return {"issues": [{"kind": "wire_overlaps_label", "label_id": "label"}]}

        adjusted, hints = clear_route_labels(drawing, layout, crosses)
        self.assertEqual(len(hints), 1)
        self.assertIs(adjusted["wires"], wires)
        self.assertEqual(adjusted["components"][0]["body_bounds"], component["body_bounds"])
        self.assertFalse(crosses(*wires[0]["points"], adjusted["components"][0]["labels"][0]["bounds"]))
        self.assertEqual(bounds["top"], 40)
