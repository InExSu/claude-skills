#!/usr/bin/env python3
"""Check static JS against the Python model, including mutated source graphs."""
from collections import deque
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
HUB = ROOT / 'drakonhub'
sys.path[:0] = [str(HUB / 'scripts'), str(ROOT / 'drakon-4-code' / 'scripts')]
from control_model import key
from drakon_concurrent import ConcurrentGroup
from drakon_format import build_diagram, parse_dsl, save_doc
from drakon_model import a_inputs_get
from compile_concurrent_js import generate


RUNNER = """
import * as m from './generated.mjs';
let text='';for await(const c of process.stdin)text+=c;
const rows=JSON.parse(text);
const result=rows.map(r=>{
    if(r.kind==='initial')return m.initial(r.input);
    if(r.kind==='replay')return m.replay(r.input,r.trace);
    const s=r.state, before=JSON.stringify(s);
    const answer={terminal:m.terminal(s),violation:m.propertyFailure(s,r.input),
      transitions:r.names.map(n=>m.transition(s,r.input,n))};
    if(JSON.stringify(s)!==before)throw Error('input changed');
    return answer;
});
console.log(JSON.stringify(result));
"""


def rows_for(group, limit=10000):
    requests, expected = [], []
    configs = edges = 0
    for args in a_inputs_get(group.domains):
        initial = group.initial(args)
        requests.append(dict(kind='initial', input=args))
        expected.append(initial)
        queue = deque([initial])
        seen = {key(initial)}
        while queue:
            state = queue.popleft()
            configs += 1
            failure = group.property_failure(state, args)
            steps = [group.transition(state, args, n) for n in group.machines]
            requests.append(dict(kind='step', state=state, input=args, names=list(group.machines)))
            expected.append(dict(terminal=group.terminal(state), violation=failure, transitions=steps))
            if failure or group.terminal(state):
                continue
            for step in steps:
                if step is None:
                    continue
                edges += 1
                target = step[0]
                k = key(target)
                if k not in seen:
                    if len(seen) >= limit:
                        raise AssertionError('verification domain exceeded bound')
                    seen.add(k)
                    queue.append(target)
    report = group.check()
    if report.get('counterexample'):
        witness = report['counterexample']
        requests.append(dict(kind='replay', input=witness['input'], trace=witness['trace']))
        expected.append(witness)
    return requests, expected, configs, edges, report


def verify(manifest, output):
    group = ConcurrentGroup(manifest)
    output.mkdir(parents=True, exist_ok=True)
    generated = output / 'generated.mjs'
    generated.write_text(generate(manifest, HUB), encoding='utf-8')
    (output / 'runner.mjs').write_text(RUNNER, encoding='utf-8')
    subprocess.run(['node', '--check', str(generated)], check=True)
    requests, expected, configs, edges, report = rows_for(group)
    run = subprocess.run(['node', str(output / 'runner.mjs')],
                         input=json.dumps(requests, ensure_ascii=False), text=True,
                         encoding='utf-8', capture_output=True, check=True)
    actual = json.loads(run.stdout)
    # Normalize Python tuples to JSON arrays before comparison.
    expected = json.loads(json.dumps(expected, ensure_ascii=False))
    if len(actual) != len(expected):
        raise AssertionError('response count differs')
    for i, (a, e) in enumerate(zip(actual, expected)):
        if key(a) != key(e):
            raise AssertionError(f'parity mismatch {i}: {requests[i]}\nJS={a}\nPython={e}')
    print(f'{manifest.parent.name}: {configs} configurations, {edges} edges, status={report["status"]}')
    return configs, edges, report


def main():
    source = HUB / 'examples' / 'concurrent-order'
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        configs, edges, report = verify(source / 'group.json', folder / 'base')
        assert (configs, edges, report['status']) == (169, 208, 'safe')
        for mutation in ('premature-shipping', 'deadlock', 'cycle', 'compensation'):
            target = folder / mutation
            shutil.copytree(source, target)
            if mutation == 'premature-shipping':
                p = target / 'order.dsl'
                changed = p.read_text().replace('Переход: WAIT', 'Переход: SHIP')
                p.write_text(changed)
                save_doc(build_diagram(parse_dsl(changed)), target / 'order.drakon')
            elif mutation == 'cycle':
                p = target / 'group.json'
                data = json.loads(p.read_text())
                data['waitModes'] = {}
                p.write_text(json.dumps(data))
            else:
                p = target / 'order.model.json'
                data = json.loads(p.read_text())
                if mutation == 'deadlock':
                    data['rules']['Оба результата получены?']['test'] = False
                else:
                    data['rules']['Вернуть деньги']['set']['refunded'] = False
                p.write_text(json.dumps(data))
            _, _, result = verify(target / 'group.json', folder / ('js-' + mutation))
            assert result['status'] == {'premature-shipping':'violation','deadlock':'deadlock',
                                         'cycle':'cycle','compensation':'violation'}[mutation]
        # Verify CLI drift detection against the exact generated bytes.
        compiler = ROOT / 'drakon-4-code' / 'scripts' / 'compile_concurrent_js.py'
        output = folder / 'base' / 'generated.mjs'
        args = [sys.executable, str(compiler), str(source/'group.json'), str(output), '--check']
        subprocess.run(args, check=True)
        output.write_text(output.read_text() + '// mutation\n')
        assert subprocess.run(args, capture_output=True).returncode == 2
    print('Concurrent JS parity and mutations: OK')


if __name__ == '__main__':
    main()
