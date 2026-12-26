import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from control_model import explore, replay


class ControlTests(unittest.TestCase):
    def test_parallel_order(self):
        initial = {'control': {'pay': 'pending', 'stock': 'pending', 'order': 'active'}, 'data': {'available': 1}}
        def edges(s, mutant=False):
            c = s['control']
            for actor in ('pay', 'stock'):
                if c[actor] == 'pending':
                    target = {'control': dict(c, **{actor: 'done'}), 'data': dict(s['data'])}
                    if actor == 'stock':
                        target['data']['available'] -= 1
                    yield actor, target
            if c['order'] == 'active' and (mutant or c['pay'] == c['stock'] == 'done'):
                yield 'ship', {'control': dict(c, order='shipped'), 'data': dict(s['data'])}
        terminal = lambda s: s['control']['order'] == 'shipped'
        invariant = lambda s: s['data']['available'] >= 0 and (not terminal(s) or s['control']['pay'] == s['control']['stock'] == 'done')
        self.assertEqual(explore(initial, edges, terminal, invariant)['status'], 'safe')
        bad = lambda s: edges(s, True)
        result = explore(initial, bad, terminal, invariant)
        self.assertEqual(result['status'], 'violation')
        self.assertEqual(replay(initial, bad, result['trace']), result['state'])
        self.assertEqual(explore(initial, edges, terminal, invariant, 1)['status'], 'incomplete')
        self.assertEqual(explore(initial, lambda s: [], terminal, invariant)['status'], 'deadlock')
        with self.assertRaises(ValueError):
            replay(initial, edges, ['ship'])

    def test_cycle_with_possible_exit_is_not_termination(self):
        def steps(s):
            if s["mode"]=="A":
                yield "ab",{"mode":"B"}
                yield "exit",{"mode":"DONE"}
            elif s["mode"]=="B":
                yield "ba",{"mode":"A"}
        initial={"mode":"A"}
        result=explore(initial,steps,lambda s:s["mode"]=="DONE",lambda s:True)
        self.assertEqual(result["status"],"cycle")
        self.assertEqual(replay(initial,steps,result["trace"]),result["state"])
        self.assertEqual(replay(initial,steps,result["trace"][:result["cycle_start"]]),result["state"])
        self.assertEqual(result["trace"],["ab","ba"])


if __name__ == '__main__':
    unittest.main()
