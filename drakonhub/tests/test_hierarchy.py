"""Независимые ожидаемые цепочки и отрицательные проверки иерархии."""
import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from drakon_format import build_diagram, parse_dsl, save_doc
from drakon_hierarchy import Hierarchy

EXAMPLE = ROOT / 'examples' / 'hierarchy'
EXPECTED = {
    '[]': ['accepted', 'reserve', 'attempt', 'attempt', 'release', 'reject'],
    '[true]': ['accepted', 'reserve', 'attempt', 'paid', 'ship'],
    '[false]': ['accepted', 'reserve', 'attempt', 'attempt', 'release', 'reject'],
    '[false,true]': ['accepted', 'reserve', 'attempt', 'attempt', 'paid', 'ship'],
    '[false,false]': ['accepted', 'reserve', 'attempt', 'attempt', 'release', 'reject'],
}


class HierarchyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        for path in EXAMPLE.iterdir():
            if path.suffix in ('.json', '.dsl', '.drakon'):
                shutil.copy2(path, self.folder / path.name)
        self.manifest = self.folder / 'hierarchy.json'

    def model(self, name, change):
        path = self.folder / (name + '.model.json')
        model = json.loads(path.read_text())
        change(model)
        path.write_text(json.dumps(model, ensure_ascii=False), encoding='utf-8')

    def dsl(self, name, change):
        path = self.folder / (name + '.dsl')
        text = change(path.read_text())
        path.write_text(text, encoding='utf-8')
        save_doc(build_diagram(parse_dsl(text)), self.folder / (name + '.drakon'))

    def h(self):
        return Hierarchy(self.manifest)

    def test_independent_routes_and_states(self):
        h = self.h()
        for available in (True, False):
            for raw, expected in EXPECTED.items():
                args = {'available': available, 'responses': json.loads(raw)}
                result = h.run(args)
                want = expected if available else ['accepted', 'reject']
                with self.subTest(args=args):
                    self.assertEqual(result['status'], 'ok')
                    self.assertEqual(result['events'], want)
                    self.assertEqual(result['outcome'], 'shipped' if want[-1] == 'ship' else 'rejected')
                    # Parent resumes only after nested child returns, not before.
                    events = result['trace']
                    for i, row in enumerate(events):
                        if row['kind'] == 'insertion':
                            self.assertEqual(events[i+1]['kind'], 'enter')
                            resume = next(j for j in range(i+1, len(events)) if events[j]['path'] == row['path'])
                            self.assertEqual(events[resume]['kind'], 'child_return')
                            self.assertEqual(events[resume]['mode'], row['mode'])
        report = h.check()
        self.assertEqual((report['status'], report['runs'], report['outcomes'], report['missing']),
                         ('ok', 10, {'shipped': 2, 'rejected': 8}, []))
        self.assertEqual(len(report['coverage']), 18)

    def test_mutate_actual_scheme_and_replay(self):
        self.dsl('order', lambda s: s.replace('Переход: SHIP', 'Переход: TEMP').replace('Переход: REJECT', 'Переход: SHIP').replace('Переход: TEMP','Переход: REJECT'))
        h = self.h()
        report = h.check()
        self.assertEqual(report['status'], 'counterexample')
        failure = report['counterexample']
        self.assertEqual(failure['machine'], 'order')
        self.assertEqual(failure['events'], ['accepted', 'ship'])
        self.assertEqual(h.run(failure['input']), failure)

    def test_mutate_child_guard_detect_parent_invariant(self):
        self.model('stock', lambda m: m['rules']['Товар доступен?'].update(test=True))
        report = self.h().check()
        self.assertEqual(report['status'], 'counterexample')
        self.assertEqual(report['counterexample']['machine'], 'stock')

    def test_limits_not_success(self):
        h = self.h()
        report = h.check(max_runs=1)
        self.assertEqual(report['status'], 'incomplete')
        run = h.run({'available': True, 'responses': [True]}, max_steps=12)
        self.assertEqual(run['status'], 'incomplete')
        self.assertGreaterEqual(len(run['frames']), 2)
        self.assertEqual(h.check(max_steps=1)['status'], 'incomplete')

    def test_missing_child(self):
        self.model('order', lambda m: m['calls']['fulfillment'].update(machine='absent'))
        with self.assertRaisesRegex(ValueError, 'неизвестная дочерняя'):
            self.h()

    def test_recursive_hierarchy(self):
        self.model('fulfillment', lambda m: m['calls']['payment'].update(machine='order', args={'available': True, 'responses': '$responses'}))
        with self.assertRaisesRegex(ValueError, 'Рекурсивный цикл'):
            self.h()

    def test_invalid_child_contract(self):
        self.model('fulfillment', lambda m: m['calls']['stock'].update(args={}))
        with self.assertRaisesRegex(ValueError, 'аргументы не совпадают'):
            self.h()

    def test_cannot_write_control(self):
        self.model('payment', lambda m: m['rules']['Записать попытку']['set'].update(mode='PAID'))
        with self.assertRaisesRegex(ValueError, 'локальные data'):
            self.h()

    def test_cannot_write_inputs(self):
        self.model('payment', lambda m: m['rules']['Записать попытку']['set'].update(responses=['lit', []]))
        with self.assertRaisesRegex(ValueError, 'локальные data'):
            self.h()

    def test_type_change_fails(self):
        self.model('payment', lambda m: m['rules']['Записать попытку']['set'].update(attempt=True))
        with self.assertRaisesRegex(ValueError, 'изменило тип'):
            self.h().run({'available': True, 'responses': [True]})

    def test_native_drift_refused(self):
        p = self.folder / 'stock.drakon'
        doc = json.loads(p.read_text())
        question = next(n for n in doc['items'].values() if n['type'] == 'question')
        question['flag1'] = 1 - question['flag1']
        p.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, 'расходятся'):
            self.h()

    def test_unknown_target(self):
        self.dsl('stock', lambda s: s.replace('Переход: RESERVED', 'Переход: UNKNOWN'))
        with self.assertRaisesRegex(ValueError, 'неизвестное состояние'):
            self.h()

    def test_bad_input_type(self):
        with self.assertRaisesRegex(ValueError, 'неверный тип входа'):
            self.h().run({'available': 1, 'responses': []})

    def test_invalid_property_after_initial(self):
        self.model('order', lambda m: m['invariants'].update({'Неверный начальный режим': ['ne', '$mode', 'NEW']}))
        result = self.h().check()['counterexample']
        self.assertEqual(len(result['trace']), 1)
        self.assertEqual(result['property'], 'Неверный начальный режим')

    def test_repeated_child_instances_are_fresh(self):
        # Два разных вызова одной машины: каждый раз собственный mode и attempt.
        self.manifest.write_text(json.dumps({'version': 1, 'root': 'order', 'machines': ['order', 'payment'], 'domains': {'responses': [[False, False]]}}))
        self.dsl('order', lambda _: "# Два вызова\n  $ Управляющее состояние\n    = NEW\n      + first\n      Переход: SECOND\n    = SECOND\n      + second\n      Переход: DONE\n    = DONE\n      Итог: done\n")
        def order_contract(m):
            m.clear()
            m.update(initialMode='NEW', inputs={'responses': 'list'}, calls={k: {'machine': 'payment', 'args': {'responses': '$responses'}} for k in ('first', 'second')}, post={'Две отдельные пары попыток': ['eq', ['count', '$events', 'attempt'], 4]}, outputs={k: ['at', ['at', ['at', '$results', k], 'data'], 'attempts'] for k in ('first', 'second')})
        self.model('order', order_contract)
        result = self.h().run({'responses': [False, False]})
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['data'], {'first': 2, 'second': 2})
        self.assertEqual(result['events'], ['attempt'] * 4)

    def test_domain_type_checked_without_cartesian_product(self):
        spec = json.loads(self.manifest.read_text())
        spec['domains']['available'] = [True, 1]
        self.manifest.write_text(json.dumps(spec))
        with self.assertRaisesRegex(ValueError, 'неверный тип'):
            self.h()

    def test_retry_loop_not_proof_of_termination(self):
        def modify(m):
            m['rules']['Остались попытки?']['test'] = True
            m['invariants'] = {'Преднамеренно ослабленный инвариант': True}
        self.model('payment', modify)
        report = self.h().run({'available': True, 'responses': [False]}, max_steps=100)
        self.assertEqual(report['status'], 'incomplete')

    def test_repeated_run_is_isolated(self):
        h = self.h()
        args = {'available': True, 'responses': [False, True]}
        first = h.run(args)
        second = h.run(args)
        self.assertEqual(first, second)
        self.assertEqual(args, {'available': True, 'responses': [False, True]})
        self.assertEqual(first['events'].count('attempt'), 2)


if __name__ == '__main__':
    unittest.main()
