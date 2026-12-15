"""Grid-based schematic drafting conventions. All coordinates are native sheet units."""

from collections import Counter, defaultdict
from itertools import pairwise
from statistics import median_low

from .wiring import normalized, pin_exit


def doglegs(path):
    return sum(abs(x-u) + abs(y-v) < 18 for (x,y), (u,v) in pairwise(path[1:-1]))


def drawing_review(wires, crossings):
    """Report visual concerns separately from electrical errors."""
    warnings = []
    junctions = {}
    counts = Counter(bends=0, length=0, crossings=0)
    for wire in wires:
        path = normalized([(p['x'], p['y']) for p in wire['points']])
        counts['bends'] += max(0, len(path)-2)
        for side in ('source', 'target'):
            end = wire[side]
            if not end.get('component_id') and not end.get('ref'):
                junctions[end['id']] = (end['x'], end['y'])
        for i, ((x,y), (u,v)) in enumerate(pairwise(path)):
            counts['length'] += abs(x-u) + abs(y-v)
            if x != u and y != v:
                kind = 'diagonal_wire'
            elif 0 < i < len(path)-2 and abs(x-u) + abs(y-v) < 18:
                kind = 'short_dogleg'
            else:
                continue
            warnings.append(dict(kind=kind, wire_ids=[wire['id']], points=[[x,y],[u,v]],
                                 suggestion='native_plan_local_routing'))
    tiles = defaultdict(list)
    for ident, (u, v) in junctions.items():
        tiles[u//18, v//18].append((ident, u, v))
    for pair, points in crossings:
        counts['crossings'] += len(points)
        for x,y in sorted(points):
            nearby = (entry for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                      for entry in tiles.get((x//18 + dx, y//18 + dy), ()))
            for ident, u, v in nearby:
                if max(abs(x-u), abs(y-v)) < 18:
                    warnings.append(dict(kind='crossing_near_junction', wire_ids=list(pair),
                                         junction_id=ident, points=[[x,y],[u,v]],
                                         suggestion='native_plan_local_placement'))
    return {'metrics': dict(counts), 'advisory_count': len(warnings), 'advisories': warnings}


def stage_moves(parts, wires, movable):
    """Propose a row/column per facing pin bank, retaining native nine-unit snaps."""
    offsets = defaultdict(list)
    bank = defaultdict(list)
    for wire in wires:
        a, b = wire['source'], wire['target']
        for pin, other in ((a,b), (b,a)):
            ref, mate = pin.get('ref'), other.get('ref')
            if ref not in movable or mate not in parts or ref == mate or ref not in parts:
                continue
            face = pin_exit(pin, parts[ref]['body_bounds'])
            opposite = pin_exit(other, parts[mate]['body_bounds'])
            if not face or opposite != (-face[0], -face[1]):
                continue
            # Move only one end of a pair. Prefer aligning simple ports to the IC.
            if mate in movable and (len(parts[ref]['pins']), ref) > (len(parts[mate]['pins']), mate):
                continue
            axis, cross = ('x','y') if face[0] else ('y','x')
            sign = face[0] or face[1]
            if (other[axis] - pin[axis])*sign < 36:
                continue
            shift = other[cross] - pin[cross]
            if shift % 9 or abs(shift) > 144:
                continue
            offsets[ref, cross].append(shift)
            if len(parts[ref]['pins']) == 1:
                bank[mate, face].append((ref, pin[axis], shift))
    aligned = {}
    for (ref, cross), values in sorted(offsets.items()):
        delta = median_low(values)
        if delta:
            dx, dy = aligned.get(ref, (0, 0))
            aligned[ref] = (dx, delta) if cross == 'y' else (delta, dy)
    if aligned:
        yield {'name':'align_facing_pins', 'moves':aligned}
    for i, ((mate, face), rows) in enumerate(bank.items()):
        if len(rows) < 2 or len({row[0] for row in rows}) != len(rows):
            continue
        lane = median_low([row[1] for row in rows])
        moves = {}
        for ref, position, delta in rows:
            step = lane-position
            if step % 9 or abs(step) > 144:
                break
            if step or delta:
                moves[ref] = (step,delta) if face[0] else (delta,step)
        else:
            if moves and moves != aligned:
                yield {'name':f'align_bank_{i}_{mate}', 'moves':moves}


def compact_plan(result):
    """Keep the entire preferred plan and sample reasons when nothing can be applied."""
    candidates = result["candidates"]
    picked = result.get("recommended")
    keep = [c for c in candidates if c["name"] == picked]
    if not keep:
        keep = candidates[:3]
    reasons = Counter(c.get("wiring_reason") or c.get("reason") or "review"
                      for c in candidates if c.get("wiring_reason") or c.get("reason") or c.get("review_reasons"))
    return {**result, "candidates":keep, "candidate_count":len(candidates),
            "ranked":result["ranked"][:3], "rejection_counts":dict(reasons.most_common(5)),
            "omitted_candidates":len(candidates)-len(keep)}
