#!/usr/bin/env python3
"""Compile validated DrakonHub hierarchy to static synchronous ES functions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

MAX_SAFE = 2**53-1
RUNTIME = Path(__file__).with_name('hierarchy-runtime.mjs')


def literal(x):
    return json.dumps(x, ensure_ascii=True, separators=(',', ':'), allow_nan=False)


def value(x):
    if isinstance(x, (list, dict)):
        return 'JSON.parse(' + literal(literal(x)) + ')'
    return literal(x)


def check_json(x, depth=0):
    if depth > 32:
        raise ValueError('JSON depth exceeds 32')
    if x is None or type(x) in (bool, str):
        return
    if type(x) is int and abs(x) <= MAX_SAFE:
        return
    if isinstance(x, (list, dict)):
        for item in (x.values() if isinstance(x, dict) else x):
            check_json(item, depth+1)
        return
    raise ValueError('Only JSON with safe integers is supported')


def expr(x):
    if isinstance(x, str) and x.startswith('$'):
        return 'read(e,' + literal(x[1:]) + ')'
    if not isinstance(x, list):
        return value(x)
    name, *args = x
    if name == 'lit':
        return value(args[0])
    a = list(map(expr, args))
    if name in ('and', 'or'):
        return '(' + (' && ' if name == 'and' else ' || ').join('bool('+v+')' for v in a) + ')'
    if name == 'if':
        return '(bool(' + a[0] + ')?' + a[1] + ':' + a[2] + ')'
    if name == 'not':
        return '!bool(' + a[0] + ')'
    return 'op(' + ','.join([literal(name), *a]) + ')'


def fields(values):
    return '{' + ','.join('['+literal(k)+']:'+expr(v) for k,v in values.items()) + '}'


def compile_machine(m):
    name=m.name
    lines=[f'function machine_{name}(c,inputs,path=[{literal(name)}]) {{',
           f'  const f=frame({literal(name)},inputs,{value(m.inputs)},{value(m.initial)},{literal(m.start)},path,check);',
           '  function check(f,c,group){const e=env(f,c);']
    for group in ('invariants','post'):
        lines.append(f'    if(group==={literal(group)}) {{')
        for key, expression in getattr(m, group).items():
            lines.append(f'      property(f,c,group,{literal(key)},{expr(expression)});')
        lines.append('    }')
    lines+=['  }','  enter(c,f);','  outer: while(true){','    let pc;','    switch(f.mode){']
    for mode, entry in m.entries.items():
        lines.append(f'      case {literal(mode)}: pc={literal(entry)}; break;')
    lines+=['      default: throw Error("Unknown mode: "+f.mode);','    }','    record(c,f,"dispatch");',
            '    while(true){','      const e=env(f,c);','      switch(pc){']
    for node_id,n in m.nodes.items():
        kind=n['type'];label=n.get('content','')
        if kind not in ('action','question','insertion'):
            continue
        lines.extend([f'        case {literal(node_id)}: {{',
                      f'          const row=record(c,f,{literal(kind)},{{node:{literal(node_id)},text:{literal(label)}}});'])
        if kind=='question':
            yes=n['one'] if n['flag1']==1 else n['two']
            no=n['two'] if n['flag1']==1 else n['one']
            lines.extend([f'          const yes=bool({expr(m.rules[label]["test"])});',
                          '          row.answer=yes?"да":"нет";',
                          f'          pc=yes?{literal(yes)}:{literal(no)}; continue;'])
        elif kind=='insertion':
            call=m.calls[label]
            lines.extend([f'          const child=machine_{call["machine"]}(c,{fields(call.get("args",{}))},[...path,{literal(label)}]);',
                          f'          record(c,f,"child_return",{{node:{literal(node_id)},child:{literal(label)},outcome:child.outcome}});',
                          f'          Object.defineProperty(f.results,{literal(label)},{{value:child,enumerable:true,writable:true,configurable:true}});',
                          f'          checkpoint(c); pc={literal(n["one"])}; continue;'])
        elif label.startswith('Переход: '):
            lines.extend([f'          row.target={literal(label[len("Переход: "):])};',
                          '          f.mode=row.target; checkpoint(c); continue outer;'])
        elif label.startswith('Итог: '):
            lines.extend([f'          return finish(c,f,row,{literal(label[len("Итог: "):])},()=>({fields(m.outputs)}));'])
        else:
            rule=m.rules[label]
            lines.append(f'          patch(f,{fields(rule.get("set",{}))});')
            if 'emit' in rule:
                lines.append(f'          row.event={literal(rule["emit"])}; c.events.push(row.event);')
            lines.append(f'          checkpoint(c); pc={literal(n["one"])}; continue;')
        lines.append('        }')
    lines+=['        default: throw Error("Unknown node: "+pc);','      }','    }','  }','}']
    return '\n'.join(lines)


def v_Contracts_Validate(o_hierarchy):
    """Reject provable mismatches. Computed values retain runtime checks."""
    from drakon_hierarchy import TYPES
    o_types = {c_type: s_name for s_name, c_type in TYPES.items()}
    for o_machine in o_hierarchy.machines.values():
        o_fields = {s_name: o_types[type(m_value)] for s_name, m_value in o_machine.initial.items()}
        o_fields.update(o_machine.inputs)
        o_fields.update(mode='str', results='object', events='list')
        for s_label, o_call in o_machine.calls.items():
            o_child = o_hierarchy.machines[o_call['machine']]
            for s_key, m_arg in o_call.get('args', {}).items():
                if isinstance(m_arg, str) and m_arg.startswith('$'):
                    s_kind = o_fields[m_arg[1:]]
                elif isinstance(m_arg, list):
                    if m_arg[0] != 'lit':
                        continue
                    s_kind = o_types[type(m_arg[1])]
                else:
                    s_kind = o_types[type(m_arg)]
                s_expected = o_child.inputs[s_key]
                if s_kind != s_expected:
                    raise ValueError(f'{o_machine.name}/{s_label}/{s_key}: expected {s_expected}, got {s_kind}')


def generate(manifest, hub):
    sys.path.insert(0, str(hub/'scripts'))
    from drakon_hierarchy import Hierarchy
    h=Hierarchy(manifest)
    v_Contracts_Validate(h)
    # Digest binds every actual native graph and executable sidecar; validated DSL
    # must round-trip exactly. Domains only define the finite verification set.
    sources={name:{'nodes':m.nodes,'model':m.model} for name,m in h.machines.items()}
    check_json(sources)
    check_json(h.domains)  # finite test domain must obey JS numeric contract too
    digest=hashlib.sha256(literal({'root':h.root,'machines':sources}).encode()).hexdigest()
    # Runtime literal is embedded to make the result self-contained. No import
    # path from schema/model is ever interpreted as code.
    runtime=RUNTIME.read_text().replace('export function ', 'function ').replace('export const ', 'const ')
    chunks=['// Generated from validated DrakonHub hierarchy. Do not edit.',
            '// Source SHA-256: '+digest,runtime,
            *(compile_machine(m) for m in h.machines.values()),
            f'export function run(input,maxSteps=1000){{return execute(machine_{h.root},input,maxSteps);}}','']
    return '\n\n'.join(chunks)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--check',action='store_true')
    p.add_argument('--hub',type=Path,default=Path(os.environ.get('DRAKONHUB_DIR',Path(__file__).resolve().parents[2]/'drakonhub')))
    args=p.parse_args()
    try:
        data=generate(args.manifest.resolve(),args.hub.resolve()).encode()
        if args.check:
            if args.output.read_bytes()!=data:
                raise ValueError('Generated JavaScript drift; regenerate from source')
        else:
            args.output.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=args.output.parent) as d:
                temp=Path(d)/'generated.mjs';temp.write_bytes(data)
                subprocess.run(['node','--check',str(temp)],check=True)
                temp.replace(args.output)
    except (ValueError,OSError,ImportError,TypeError,KeyError,IndexError,RecursionError,subprocess.CalledProcessError) as e:
        print(str(e),file=sys.stderr);return 2
    print('OK: '+str(args.output));return 0


if __name__=='__main__':
    sys.exit(main())
