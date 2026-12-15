"""Read-only compact views, bounded to one gateway session."""

from collections import OrderedDict
from hashlib import sha256
import json


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:24]


class CircuitViews:
    def __init__(self):
        self.history = OrderedDict()

    def read(self, state, since=None, refs=None, detail="compact"):
        groups = ("components", "wires", "nets")
        rows = {}
        for key in groups:
            if key not in state:
                continue
            items = state[key]
            if not isinstance(items, list):
                raise ValueError(f"Unsupported {key} format. Use native_get_circuit_state.")
            rows[key] = {}
            for row in items:
                ident = row.get("id", row.get("name"))
                if ident is None or ident in rows[key]:
                    raise ValueError(f"Missing or duplicate {key} ID. Use native_get_circuit_state.")
                rows[key][ident] = row
        if "components" not in rows:
            raise ValueError("No component list in native state")
        hashes = {key: {i: fingerprint(v) for i,v in data.items()} for key,data in rows.items()}
        revision = fingerprint(hashes)
        result = {"revision": revision, "counts": {k: len(v) for k,v in rows.items()}}
        if state.get("unassigned_hidden_power_pins"):
            result["unassigned_hidden_power_pins"] = state["unassigned_hidden_power_pins"]
        if since is not None and since not in self.history:
            raise ValueError("Unknown or expired revision. Request a fresh snapshot.")
        previous = self.history.get(since, {})
        if since is not None:
            result["removed"] = {k: [i for i in old if i not in hashes.get(k,{})]
                                 for k,old in previous.items()}
        for key,data in rows.items():
            if not since and key != "components" and detail == "compact":
                continue
            values = []
            for ident,row in data.items():
                if hashes[key][ident] == previous.get(key,{}).get(ident):
                    continue
                if refs and key == "components" and row.get("ref") not in refs:
                    continue
                if detail == "full":
                    values.append(row)
                else:
                    item = {k: row[k] for k in ("id", "ref", "name", "value", "x", "y", "net") if k in row}
                    if key == "components" and len(row.get("transform") or ()) == 6:
                        item["x"], item["y"] = row["transform"][-2:]
                    if key == "wires":
                        for side in ("source", "target"):
                            end = row.get(side, {})
                            item[side] = [end.get("ref"), end.get("pin")] if end.get("ref") else end.get("id")
                    values.append(item)
            result[key] = values
        self.history[revision] = hashes
        self.history.move_to_end(revision)
        if len(self.history) > 8:
            self.history.popitem(last=False)
        return result
