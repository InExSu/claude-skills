#!/usr/bin/env python3
"""Compile validated DrakonHub concurrent groups to standalone ES modules."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from compile_hierarchy_js import check_json, expr, fields, literal, value

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = Path(__file__).with_name('hierarchy-runtime.mjs')
CONCURRENT_RUNTIME = Path(__file__).with_name('concurrent-runtime.mjs')


def compile_properties(function, invariants, post):
    lines = [f'function {function}(e,group){{']
    for name, props in (('invariants', invariants), ('post', post)):
        lines.append(f'  if(group==={literal(name)}){{')
        for label, expression in props.items():
            lines.append(f'    if(!bool({expr(expression)}))return {literal(label)};')
        lines.append('  }')
    lines.extend(['  return null;', '}'])
    return '\n'.join(lines)


def compile_handler(m):
    name = m.name
    lines = [f'function handler_{name}(s,args,snapshot,mode,records){{',
             '  let pc;',
             '  switch(mode){']
    for mode, entry in m.entries.items():
        lines.append(f'    case {literal(mode)}: pc={literal(entry)}; break;')
    lines += ['    default: throw Error("Unknown mode: "+mode);',
              '  }', '  while(true){',
              f'    const e=environment(s,args,{literal(name)},snapshot);',
              '    switch(pc){']
    for node_id, n in m.nodes.items():
        kind, label = n['type'], n.get('content', '')
        if kind not in ('action', 'question'):
            continue
        lines += [f'      case {literal(node_id)}: {{',
                  f'        const row={{node:{literal(node_id)},type:{literal(kind)},text:{literal(label)}}};',
                  '        records.push(row);']
        if kind == 'question':
            yes = n['one'] if n['flag1'] == 1 else n['two']
            no = n['two'] if n['flag1'] == 1 else n['one']
            lines += [f'        const yes=bool({expr(m.rules[label]["test"])});',
                      '        row.answer=yes?"да":"нет";',
                      f'        pc=yes?{literal(yes)}:{literal(no)}; continue;']
        elif label.startswith('Переход: '):
            lines += [f'        row.target={literal(label[len("Переход: "):])};',
                      f'        ownSet(s.control,{literal(name)},row.target); return;']
        elif label.startswith('Итог: '):
            lines += [f'        row.outcome={literal(label[len("Итог: "):])};',
                      f'        ownSet(s.results,{literal(name)},{{outcome:row.outcome,data:copy({fields(m.outputs)})}});',
                      '        return;']
        else:
            rule = m.rules[label]
            lines.append(f'        applyData(s,{literal(name)},{fields(rule.get("set",{}))});')
            if 'emit' in rule:
                lines.append(f'        row.event={literal(rule["emit"])}; s.events.push(row.event);')
            lines.append(f'        pc={literal(n["one"])}; continue;')
        lines.append('      }')
    lines += ['      default: throw Error("Unknown node: "+pc);', '    }', '  }', '}']
    return '\n'.join(lines)


def generate(manifest, hub):
    sys.path.insert(0, str(hub / 'scripts'))
    from drakon_concurrent import ConcurrentGroup
    from drakon_model import o_json_load
    h = ConcurrentGroup(manifest)
    sources = {'manifest': o_json_load(manifest),
               'machines': {name: {'nodes': m.nodes, 'model': m.model}
                            for name, m in h.machines.items()}}
    check_json(sources)
    digest = hashlib.sha256(literal(sources).encode()).hexdigest()
    spec = dict(names=list(h.machines), root=h.root, domainKeys=sorted(h.domains),
                shared=h.shared, bindings=h.bindings, reads=h.reads, waits=h.waits,
                machines={name: dict(start=m.start, inputs=m.inputs, initial=m.initial)
                          for name, m in h.machines.items()})
    common = RUNTIME.read_text().replace('export function ', 'function ').replace('export const ', 'const ')
    handlers = '{' + ','.join('[' + literal(n) + ']:handler_' + n for n in h.machines) + '}'
    properties = '{' + ','.join('[' + literal(n) + ']:property_' + n for n in h.machines) + '}'
    chunks = ['// Generated from validated DrakonHub concurrent group. Do not edit.',
              '// Source SHA-256: ' + digest, common,
              'const SPEC=' + value(spec) + ';',
              *(compile_handler(m) for m in h.machines.values()),
              *(compile_properties('property_' + n, m.invariants, m.post)
                for n, m in h.machines.items()),
              compile_properties('groupProperty', h.invariants, h.post),
              'const HANDLERS=' + handlers + ';',
              'const PROPERTIES=' + properties + ';',
              CONCURRENT_RUNTIME.read_text(), '']
    return '\n\n'.join(chunks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--hub', type=Path, default=Path(os.environ.get('DRAKONHUB_DIR', ROOT / 'drakonhub')))
    args = parser.parse_args()
    try:
        data = generate(args.manifest.resolve(), args.hub.resolve()).encode()
        if args.check:
            if args.output.read_bytes() != data:
                raise ValueError('Generated JavaScript drift; regenerate from source')
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=args.output.parent) as folder:
                temp = Path(folder) / 'generated.mjs'
                temp.write_bytes(data)
                subprocess.run(['node', '--check', str(temp)], check=True)
                temp.replace(args.output)
    except (ValueError, OSError, ImportError, TypeError, KeyError, IndexError,
            RecursionError, subprocess.CalledProcessError) as e:
        print(str(e), file=sys.stderr)
        return 2
    print('OK: ' + str(args.output))
    return 0


if __name__ == '__main__':
    sys.exit(main())
