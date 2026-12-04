"""Compare a native schematic with a reference pin-to-net specification."""

from collections import defaultdict


def verify_schematic_nets(connectivity, expected_nets, strict=True):
    if not expected_nets:
        raise ValueError("Provide at least one reference net")

    parts_by_ref = defaultdict(list)
    parts_by_id = {}
    actual_members = defaultdict(dict)
    for part in connectivity["components"]:
        parts_by_ref[part["ref"].casefold()].append(part)
        parts_by_id[part["id"]] = part
        for pin in part["pins"]:
            if pin["net"] is not None:
                actual_members[pin["net"]][pin["id"]] = {
                    "ref": part["ref"], "component_id": part["id"], "pin": pin["name"],
                }

    issues = []
    expected_members = {}
    labels_by_actual = defaultdict(set)
    results = {}
    for label, terminals in expected_nets.items():
        if not label.strip() or len(terminals) < 2:
            raise ValueError("Each reference net needs a name and at least two terminals")
        groups = defaultdict(list)
        for ref, name in terminals:
            parts = [parts_by_id[ref]] if ref in parts_by_id else parts_by_ref.get(ref.casefold(), ())
            found = [(part, pin) for part in parts for pin in part["pins"]
                     if pin["name"].casefold() == name.casefold()]
            if len(found) != 1:
                issues.append({"kind": "unknown_terminal" if not found else "ambiguous_terminal",
                               "expected_net": label, "ref": ref, "pin": name})
                continue
            part, pin = found[0]
            if pin["id"] in expected_members:
                raise ValueError(f"Reference terminal {ref}.{name} occurs more than once")
            expected_members[pin["id"]] = label
            terminal = {"ref": part["ref"], "component_id": part["id"], "pin": pin["name"]}
            actual = pin["net"]
            if actual is None:
                issues.append({"kind": "unconnected_terminal", "expected_net": label, **terminal})
                continue
            groups[actual].append(terminal)
            labels_by_actual[actual].add(label)
        results[label] = {"actual_nets": dict(groups), "expected_terminal_count": len(terminals)}
        if len(groups) > 1:
            issues.append({"kind": "split_net", "expected_net": label, "actual_nets": list(groups)})

    for actual, labels in labels_by_actual.items():
        if len(labels) > 1:
            issues.append({"kind": "merged_nets", "actual_net": actual, "expected_nets": sorted(labels)})
        if strict:
            extra = [terminal for ident, terminal in actual_members[actual].items() if ident not in expected_members]
            if extra:
                issues.append({"kind": "unexpected_terminals", "actual_net": actual, "terminals": extra})
    return {"passed": not issues, "nets": results, "issues": issues}
