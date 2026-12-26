#!/usr/bin/env python3
"""Compile finite concurrent native DRAKON group into static JS handlers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from compile_hierarchy_js import literal, value, expr, fields, check_json, RUNTIME

SCHEDULER=Path(__file__).with_name('concurrent-runtime.mjs')


def checks(function, actor, groups):
    lines=[f'function {function}(e,group){{']
    for group, props in groups:
        lines.append(f'  if(group==={literal(group)}){{')
        for label, expression in props.items():
            lines.append(f'    if(!bool({expr(expression)}))return {{actor:{literal(actor)},group,property:{literal(label)}}};')
        lines.append('  }')
    lines.append('  return null;');lines.append('}')
    return '\n'.join(lines)


def compile_machine(m):
    name=literal(m.name)
    lines=[f'function handler_{m.name}(target,args,snapshot,records,mode){{',
           '  let pc;','  switch(mode){']
    for mode,entry in m.entries.items():
        lines.append(f'    case {literal(mode)}: pc={literal(entry)}; break;')
    lines+=['    default: throw Error("Unknown mode: "+mode);','  }','  while(true){',
            f'    const e=groupEnv(target,args,{name},snapshot);','    switch(pc){']
    for node_id,n in m.nodes.items():
        kind=n['type'];label=n.get('content','')
        if kind not in ('action','question'):continue
        lines.extend([f'      case {literal(node_id)}: {{',
                      f'        const row={{node:{literal(node_id)},type:{literal(kind)},text:{literal(label)}}}; records.push(row);'])
        if kind=='question':
            yes=n['one'] if n['flag1']==1 else n['two'];no=n['two'] if n['flag1']==1 else n['one']
            lines.extend([f'        const yes=bool({expr(m.rules[label]["test"])});',
                          '        row.answer=yes?"да":"нет";',
                          f'        pc=yes?{literal(yes)}:{literal(no)}; continue;'])
        elif label.startswith('Переход: '):
            lines.extend([f'        row.target={literal(label[len("Переход: "):])}; target.control[{name}]=row.target; return;'])
        elif label.startswith('Итог: '):
            lines.extend([f'        row.outcome={literal(label[len("Итог: "):])};',
                          f'        const data={fields(m.outputs)}; checkJson(data);',
                          f'        own(target.results,{name},{{outcome:row.outcome,data:copy(data)}}); return;'])
        else:
            rule=m.rules[label]
            lines.extend([f'        const changes={fields(rule.get("set",{}))}; checkJson(changes);',
                          f'        for(const [k,v] of Object.entries(changes))requireGroup(type(v)===type(read(target.data[{name}],k)),{name}+": changed local data type "+k);',
                          f'        for(const [k,v] of Object.entries(changes))own(target.data[{name}],k,copy(v));'])
            if 'emit' in rule:
                lines.append(f'        row.event={literal(rule["emit"])}; target.events.push(row.event);')
            lines.append(f'        pc={literal(n["one"])}; continue;')
        lines.append('      }')
    lines+=['      default: throw Error("Unknown node: "+pc);','    }','  }','}']
    return '\n'.join(lines)


def generate(manifest,hub):
    sys.path.insert(0,str(hub/'scripts'))
    from drakon_concurrent import ConcurrentGroup
    from drakon_model import o_json_load
    group=ConcurrentGroup(manifest)
    source={'group':o_json_load(manifest),'machines':{name:{'nodes':m.nodes,'model':m.model} for name,m in group.machines.items()}}
    check_json(source)
    # Reuse exactly the expression/JSON prefix of the trusted #15 runtime,
    # without embedding its distinct sequential activation engine.
    runtime, marker, _ = RUNTIME.read_text().partition('class Bound extends Error {}')
    if not marker:raise ValueError('Hierarchy helper boundary changed; review shared runtime')
    scheduler=SCHEDULER.read_text()
    digest=hashlib.sha256((literal(source)+runtime+scheduler).encode()).hexdigest()
    # No second graph is included: only contracts and separate static handlers.
    spec={'root':group.root,'domains':group.domains,'bindings':group.bindings,
          'shared':group.shared,'resultReads':group.reads,'waitModes':group.waits,
          'machines':{name:{'start':m.start,'states':sorted(m.states),'initial':m.initial,'inputs':m.inputs}
                      for name,m in group.machines.items()}}
    # Embed only fixed trusted source; reuse the #15 type, expression and JSON helpers.
    runtime=runtime.replace('export function ','function ').replace('export const ','const ')
    chunks=['// Generated from validated concurrent native DRAKON group. Do not edit.',
            '// Graph/model/runtime SHA-256: '+digest,
            runtime,scheduler,'const spec='+value(spec)+';',
            *(compile_machine(m) for m in group.machines.values()),
            *(checks('checks_'+m.name,m.name,[('invariants',m.invariants),('post',m.post)]) for m in group.machines.values()),
            checks('checkGroup',group.root,[('group-invariants',group.invariants),('group-post',group.post)]),
            'const machineHandlers={'+','.join('['+literal(n)+']:handler_'+n for n in group.machines)+'};',
            'const machineChecks={'+','.join('['+literal(n)+']:checks_'+n for n in group.machines)+'};','']
    return '\n\n'.join(chunks)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--check',action='store_true')
    p.add_argument('--hub',type=Path,default=Path(os.environ.get('DRAKONHUB_DIR',Path(__file__).resolve().parents[2]/'drakonhub')))
    a=p.parse_args()
    try:
        if a.output.suffix!='.mjs':raise ValueError('Output must be a separate .mjs file')
        data=generate(a.manifest.resolve(),a.hub.resolve()).encode()
        if a.check:
            if a.output.read_bytes()!=data:raise ValueError('Generated JavaScript drift; regenerate from source')
        else:
            a.output.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=a.output.parent) as d:
                temp=Path(d)/'generated.mjs';temp.write_bytes(data)
                subprocess.run(['node','--check',str(temp)],check=True)
                temp.replace(a.output)
    except (ValueError,OSError,ImportError,TypeError,KeyError,IndexError,RecursionError,subprocess.CalledProcessError) as e:
        print(str(e),file=sys.stderr);return 2
    print('OK: '+str(a.output));return 0


if __name__=='__main__':sys.exit(main())
