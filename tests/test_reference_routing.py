from unittest import TestCase

from multisim_unified_mcp.layout_workflow import (
    apply_reviewed_layout, layout_identity, reference_route_preview, register_layout_plan,
)
from multisim_unified_mcp.wiring import terminal_groups

CLEAN = lambda *_: {'issues': []}
INTERSECTS = lambda *_: False


def wire(ident, xy, ends=None):
    points = [dict(x=x, y=y) for x, y in xy]
    ends = ends or (ident + 'a', ident + 'b')
    return {'id': ident, 'points': points, 'net': 'SIG',
            'source': {**points[0], 'id': ends[0]},
            'target': {**points[-1], 'id': ends[1]}}


def sheet(*wires):
    return {'components': [], 'wires': list(wires),
            'page': {'bounds': {'left': 0, 'right': 99, 'top': 0, 'bottom': 99}}}


class Host:
    def __init__(self, before):
        self.before = self.current = before
        self.path = 'working.ms14'
        self.adjust = lambda wires: wires
        self.edits = 0
        self.undone = 0

    def call(self, name, args=None):
        if name == 'circuitState':
            assert args == {'include_nets': True}
        return {'projectPath': self.path} if name == 'inspect' else self.current

    def edit_sequence(self, operations, bindings):
        self.edits += 1
        assert all(edit['operation'] == 'route_wire' for edit in operations)
        routes = {operation['arguments']['wire_id']: operation['arguments']['points']
                  for operation in operations if operation['operation'] == 'route_wire'}
        wires = [{**w, 'points': routes.get(w['id'], w['points'])} for w in self.current['wires']]
        self.current = {**self.current, 'wires': self.adjust(wires)}
        return {'undo_depth': 1}

    def history(self, name):
        assert name == 'undo'
        self.undone += 1
        self.current = self.before
        return {'ok': True}


class RollbackError(RuntimeError):
    def __init__(self, message, recovery):
        super().__init__(message)


class ReferenceRoutingTest(TestCase):
    original = [(0, 0), (36, 0)]
    path = [(0, 0), (0, 9), (36, 9), (36, 0)]

    def preview(self, state, changes):
        return reference_route_preview(state, changes, CLEAN, INTERSECTS)

    def test_unknown_empty_diagonal_duplicate_and_wrong_coordinates(self):
        state = sheet(wire('a', self.original))
        for request, message in [
            ({}, 'at least one'), ({'missing': self.path}, 'Unknown wire IDs'),
            ({'a': [(0, 0)]}, 'two integer'), ({'a': [(0, 0), (36.0, 0)]}, 'integer'),
            ({'a': [(0, 0), (10, 4), (36, 0)]}, 'orthogonal'),
            ({'a': [(0, 0), (0, 0), (36, 0)]}, 'duplicate'),
            ({'a': [(36, 0), (0, 0)]}, 'exact source'),
            ({'a': [(0, 0), (0, -9), (36, -9), (36, 0)]}, 'bounds'),
            ({'a': [(0, 0), (24, 0), (12, 0), (36, 0)]}, 'backtracks'),
            ({'a': [(0, 0), (0, 20), (12, 20), (12, 9), (0, 9), (0, 6), (36, 6), (36, 0)]},
             'intersects itself'),
        ]:
            with self.subTest(request=request), self.assertRaisesRegex(ValueError, message):
                self.preview(state, request)

    def test_native_junction_is_retained_and_ordinary_crossing_allowed(self):
        state = sheet(wire('a', self.original, ('pin', 'junction')),
                      wire('b', [(36, 0), (54, 0)], ('junction', 'b')),
                      wire('c', [(18, 4), (18, 14)]))
        result, operations, exact = self.preview(state, {'a': self.path})
        self.assertEqual(result['new_blocking_issue_count'], 0)
        self.assertEqual(exact, {'a': self.path})
        self.assertEqual([edit['arguments']['wire_id'] for edit in operations], ['a'])
        self.assertEqual(state['wires'][0]['points'], [dict(x=x, y=y) for x, y in self.original])

    def test_different_net_touch_and_shared_segment_are_blocked(self):
        for b, expected in [
            (wire('b', [(18, 4), (18, 9)]), 'ambiguous_wire_touch'),
            (wire('b', [(18, 9), (26, 9)]), 'distinct_wires_overlap'),
            (wire('b', [(36, 0), (36, 9), (20, 9)], ('junction', 'b')),
             'shared_segment_without_native_split'),
        ]:
            with self.subTest(expected=expected):
                state = sheet(wire('a', self.original, ('pin', 'junction')), b)
                result, operations, _ = self.preview(state, {'a': self.path})
                self.assertIn(expected, result['new_blocking_issue_kinds'])
                self.assertEqual(operations, [])

    def test_plan_noop_does_not_schedule_edit(self):
        self.assertEqual(self.preview(sheet(wire('a', self.original)),
                                      {'a': [(0, 0), (9, 0), (36, 0)]})[1], [])

    def test_apply_rejects_stale_and_undoes_native_deviation(self):
        original = sheet(wire('a', self.original), wire('b', [(54, 0), (72, 0)]))
        _, operations, exact = self.preview(original, {'a': self.path})

        def apply(host, stale=False):
            plans = {}
            plan_id = register_layout_plan(plans, layout_identity(host, original), operations,
                                           terminal_groups(original['wires']), exact_routes=exact)
            if stale:
                host.path = 'other.ms14'
            return apply_reviewed_layout(host, plans[plan_id], CLEAN, INTERSECTS, RollbackError)

        self.assertTrue(apply(Host(original))['reference_routes_verified'])
        host = Host(original)
        with self.assertRaisesRegex(ValueError, 'changed after preview'):
            apply(host, stale=True)
        self.assertEqual(host.edits, 0)
        deviations = [
            lambda w: [{**w[0], 'points': original['wires'][0]['points']}, w[1]],
            lambda w: [w[0], {**w[1], 'source': {**w[1]['source'], 'id': 'different'}}],
            lambda w: [w[0], {**w[1], 'net': 'different'}],
            lambda w: [w[0], {**w[1], 'points': [{'x':54,'y':0},{'x':54,'y':9},{'x':72,'y':9},{'x':72,'y':0}]}],
        ]
        for adjust in deviations:
            host = Host(original)
            host.adjust = adjust
            with self.assertRaisesRegex(RollbackError, 'was undone'):
                apply(host)
            self.assertEqual(host.undone, 1)
            self.assertIs(host.current, original)
