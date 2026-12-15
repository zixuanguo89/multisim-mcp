"""Bind a reviewed layout plan to the native document and check the applied edit."""

from hashlib import sha256
from itertools import combinations, pairwise
import json
from pathlib import Path
from uuid import uuid4

from .wiring import nearby_pairs, contacts, normalized, proper_crossing, rectangle, terminal_groups, wire_body_clearance_issues, wire_networks, wire_overlaps


def layout_identity(host, state):
    document = host.call('inspect')['projectPath']
    content = json.dumps((document, state), sort_keys=True, separators=(',', ':'))
    return sha256(content.encode()).hexdigest()


def register_layout_plan(plans, identity, operations, expected, *, exact_routes=None):
    ident = uuid4().hex
    plans[ident] = (identity, operations, expected)
    if exact_routes is not None:
        plans[ident] += (exact_routes,)
    if len(plans) > 24:
        plans.pop(next(iter(plans)))
    return ident


def placement_operations(state, candidate, component_ids=None):
    junctions = {wire[end]['id']: wire[end] for wire in state['wires'] for end in ('source', 'target')
                 if not wire[end].get('ref') and not wire[end].get('component_id')}
    operations = [{'operation': 'move_component_preserving_wiring',
                   'arguments': {'component_ref': (component_ids or {}).get(ref, ref), 'dx': dx, 'dy': dy}}
                  for ref, (dx, dy) in candidate['moves'].items() if dx or dy]
    operations.extend({'operation': 'move_junction', 'arguments': {
        'junction_id': ident, 'x': junctions[ident]['x'] + dx, 'y': junctions[ident]['y'] + dy}}
        for ident, (dx, dy) in candidate.get('junction_moves', {}).items() if dx or dy)
    operations.extend({'operation': 'route_wire', 'arguments': route} for route in candidate['routes'])
    return operations


def checked_layout_issues(state, check_layout, intersects):
    wires = state['wires']
    relevant = [i for i in check_layout(state['components'], wires)['issues']
                if i['severity']=='error' or i['kind'] in {
                    'wire_crosses_component', 'component_overlap', 'wire_overlaps_label', 'label_overlap',
                }]
    relevant += wire_body_clearance_issues(state['components'], wires, intersects)
    relevant += [i for i in wire_overlaps(wires) if i['kind']=='distinct_wires_overlap']
    keys = {(i['kind'],i.get('wire'),i.get('component'),tuple(i.get('components', ())),
             i.get('other_component'), i.get('label_kind'), tuple(i.get('label_kinds', ())),
             tuple(sorted(i.get('wire_ids', ()))),tuple((p['x'],p['y']) for p in i.get('points', ()))) for i in relevant}
    networks = wire_networks(wires)
    paths = [(wire, normalized([(p['x'], p['y']) for p in wire['points']])) for wire in wires]
    for (first, a), (second, b) in nearby_pairs(paths):
        if networks[first['source']['id']] == networks[second['source']['id']]:
            continue
        for _, x, y, right, bottom in contacts(a, first, [(second, b)]):
            if (x, y) == (right, bottom) and not proper_crossing(a, b, x, y):
                keys.add(('ambiguous_wire_touch', frozenset((first['id'], second['id'])), x, y))
    return keys


def apply_reviewed_layout(host, plan, check_layout, intersects, rollback_error, image_prefix=None, region=None):
    identity, operations, expected, *extra = plan
    def read_state():
        if extra:
            return host.call('circuitState', {'include_nets': True})
        return host.call('circuitState')

    before = read_state()
    if layout_identity(host, before) != identity:
        raise ValueError('The active schematic changed after preview. Generate a fresh plan.')
    existing = checked_layout_issues(before, check_layout, intersects)
    images = {}
    if image_prefix:
        prefix = Path(image_prefix)
        if not prefix.is_absolute():
            raise ValueError('The image prefix must be an absolute path')
        images = {stage: str(prefix.with_name(f'{prefix.name}-{stage}.png')) for stage in ('before','after')}
        if any(Path(path).exists() for path in images.values()):
            raise FileExistsError('Choose an unused prefix for the comparison images')

    def export(stage):
        if images:
            host.export_image(images[stage],False,96,1.0,region,False,18,False,False)

    sheet_edits = [operation['arguments'] for operation in operations if operation['operation'] == 'sheetSize']
    if images and region is None and sheet_edits:
        page = before['page']['bounds']
        region = {**page, 'right': page['left'] + sheet_edits[0]['width'],
                  'bottom': page['top'] + sheet_edits[0]['height']}
    export('before')
    if not operations:
        export('after')
        return {'applied':False,'terminal_groups_verified':True,'images':images}
    # Exact paths already include the anchors. Global repair can move otherwise
    # untouched off-grid parts and junctions, so only placement plans need it.
    edits = operations if extra else [*operations, {'operation':'repair_wire_geometry'}]
    result = host.edit_sequence(edits,{})
    try:
        after = read_state()
        if terminal_groups(after['wires']) != expected:
            raise RuntimeError('Terminal groups differ from the reviewed plan')
        if extra:
            expected_paths = extra[0]
            if wire_endpoints(before['wires']) != wire_endpoints(after['wires']):
                raise RuntimeError('Native wire net or endpoint identities changed')
            actual_by_id = {wire['id']: coordinates(wire['points']) for wire in after['wires']}
            for wire in before['wires']:
                wire_id = wire['id']
                path = expected_paths.get(wire_id, coordinates(wire['points']))
                if normalized(actual_by_id[wire_id]) != normalized(path):
                    raise RuntimeError(f'Native route differs from the reviewed path: {wire_id}')
        if sheet_edits and any(after['page'][key] != value for key, value in sheet_edits[0].items()):
            raise RuntimeError('Canvas dimensions differ from the reviewed plan')
        introduced = checked_layout_issues(after,check_layout,intersects) - existing
        if introduced:
            raise RuntimeError('New layout issues: ' + ', '.join(sorted({i[0] for i in introduced})))
        export('after')
    except Exception as exc:
        recovery = host.history('undo')
        raise rollback_error(f'Layout plan was undone: {exc}',recovery) from exc
    return {'applied':True,'terminal_groups_verified':True,'new_layout_issues':0,
            **({'reference_routes_verified':True} if extra else {}),
            'undo_depth':result['undo_depth'],'images':images}


def coordinates(points):
    return [(point['x'], point['y']) for point in points]


def wire_endpoints(wires):
    return {wire['id']: (wire.get('net'), wire.get('net_name'), wire.get('net_id'),
                         tuple((wire[key]['id'], wire[key]['x'], wire[key]['y'])
                               for key in ('source', 'target'))) for wire in wires}


def junction_lookalikes(wires):
    """Reject branches without a native shared endpoint, even on the same net."""
    networks = wire_networks(wires)
    paths = [(wire, normalized(coordinates(wire['points']))) for wire in wires]
    issues = set()
    for (first, a), (second, b) in nearby_pairs(paths):
        if networks[first['source']['id']] != networks[second['source']['id']]:
            continue
        pair = frozenset((first['id'], second['id']))
        for _, x, y, right, bottom in contacts(a, first, [(second, b)]):
            if (x, y) == (right, bottom) and not proper_crossing(a, b, x, y):
                issues.add(('same_net_touch_without_junction', pair, x, y))
    for issue in wire_overlaps(wires):
        if issue['kind'] == 'shared_wire_segment':
            issues.add(('shared_segment_without_native_split', frozenset(issue['wire_ids']),
                        *coordinates(issue['points'])))
    return issues


def self_intersecting(path):
    segments = list(enumerate(rectangle(a, b) for a, b in pairwise(path)))
    for (i, (left, top, right, bottom)), (j, (l, t, r, b)) in combinations(segments, 2):
        x0, y0, x1, y1 = max(left, l), max(top, t), min(right, r), min(bottom, b)
        if x0 <= x1 and y0 <= y1 and (j != i + 1 or x0 < x1 or y0 < y1):
            return True
    return False


def reference_route_preview(state, routes, check_layout, intersects):
    """Preflight a drawing-only edit; wire topology and saved files are untouched."""
    if not routes:
        raise ValueError('Supply at least one native wire ID and path')
    wires = {wire['id']: wire for wire in state['wires']}
    unknown = set(routes) - wires.keys()
    if unknown:
        raise ValueError(f'Unknown wire IDs: {", ".join(sorted(unknown))}')
    changes = []
    exact = {}
    bounds = state.get('page', {}).get('bounds')
    for wire_id, raw in routes.items():
        wire = wires[wire_id]
        path = [tuple(point) for point in raw]
        if len(path) < 2 or any(len(p) != 2 or any(type(v) is not int for v in p) for p in path):
            raise ValueError(f'{wire_id}: supply at least two integer [x,y] points')
        source, target = coordinates([wire['source'], wire['target']])
        if (path[0], path[-1]) != (source, target):
            raise ValueError(f'{wire_id}: expected exact source {source} and target {target}')
        if any(a == b or (a[0] != b[0] and a[1] != b[1]) for a, b in pairwise(path)):
            raise ValueError(f'{wire_id}: duplicate or non-orthogonal consecutive points')
        if self_intersecting(path):
            raise ValueError(f'{wire_id}: path backtracks or intersects itself')
        if bounds and any(not (bounds['left'] <= x <= bounds['right'] and
                               bounds['top'] <= y <= bounds['bottom']) for x, y in path):
            raise ValueError(f'{wire_id}: path falls outside the native sheet bounds')
        if normalized(path) != normalized(coordinates(wire['points'])):
            points = [dict(x=x, y=y) for x, y in path]
            changes.append({'wire_id': wire_id, 'points': points})
            exact[wire_id] = path
    replacement = {change['wire_id']: change['points'] for change in changes}
    predicted = {**state, 'wires': [{**wire, 'points': replacement.get(wire['id'], wire['points'])}
                                   for wire in state['wires']]}
    def issues(drawing):
        return checked_layout_issues(drawing, check_layout, intersects) | junction_lookalikes(drawing['wires'])

    introduced = issues(predicted) - issues(state)
    if introduced:
        return {'plan_id': None, 'changes': changes, 'new_blocking_issue_count': len(introduced),
                'new_blocking_issue_kinds': sorted({issue[0] for issue in introduced})}, [], {}
    operations = [{'operation': 'route_wire', 'arguments': change} for change in changes]
    return {'plan_id': None, 'changes': changes, 'new_blocking_issue_count': 0,
            'new_blocking_issue_kinds': []}, operations, exact
