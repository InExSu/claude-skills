#!/usr/bin/env python3
"""Compile one native parent and its validated concurrent child group v1."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from compile_hierarchy_js import literal,value,expr,fields,check_json
from compile_concurrent_js import generate as compile_child,checks

RUNTIME=Path(__file__).with_name('composition-runtime.mjs')
# Explicit trusted export boundary: no duplicated child handlers or graph.
CHILD_EXPORTS='\nexport {groupFailure,groupTerminal,groupSuccessors,canonical,cycleTrace,domain,copy,type,read,bool,op,eq,checkJson,own};\n'


def parent_nodes(m):
    lines=['function parentEntry(mode){switch(mode){']
    for mode,entry in m.entries.items():
        lines.append(f'  case {literal(mode)}: return {literal(entry)};')
    lines+=['  default: throw Error("Unknown parent mode: "+mode);','}}',
            'function parentNode(frame,args,budget){const e=parentEnv(frame,args);switch(frame.pc){']
    for node_id,n in m.nodes.items():
        kind=n['type'];label=n.get('content','')
        if kind not in ('action','question','insertion'):continue
        lines.extend([f'  case {literal(node_id)}: {{',
                      f'    const row=recordParent(frame,budget,{literal(kind)},{{node:{literal(node_id)},text:{literal(label)}}});'])
        if kind=='question':
            yes=n['one'] if n['flag1']==1 else n['two'];no=n['two'] if n['flag1']==1 else n['one']
            lines.extend([f'    const yes=bool({expr(m.rules[label]["test"])});',
                          '    row.answer=yes?"да":"нет";',
                          f'    frame.pc=yes?{literal(yes)}:{literal(no)}; return null;'])
        elif kind=='insertion':
            lines.extend([f'    requireCompose(!Object.hasOwn(frame.results,{literal(label)}),"Repeated group activation unsupported");',
                          f'    const childArgs={fields(m.calls[label].get("args",{}))}; checkJson(childArgs);',
                          '    return {status:"group",args:copy(childArgs)};'])
        elif label.startswith('Переход: '):
            lines.extend([f'    row.target={literal(label[len("Переход: "):])}; frame.mode=row.target; frame.pc=null;',
                          '    return parentViolation(frame,args);'])
        elif label.startswith('Итог: '):
            lines.extend(['    const violation=parentFailure(frame,args,"post");if(violation)return {status:"violation",violation};',
                          f'    const data={fields(m.outputs)};checkJson(data);row.result={literal(label[len("Итог: "):])};',
                          '    return {status:"ok",outcome:row.result,data:copy(data)};'])
        else:
            rule=m.rules[label]
            lines.extend([f'    const changes={fields(rule.get("set",{}))};checkJson(changes);',
                          '    for(const [k,v] of Object.entries(changes))requireCompose(type(v)===type(read(frame.data,k)),k+": changed parent data type");',
                          '    for(const [k,v] of Object.entries(changes))own(frame.data,k,copy(v));'])
            if 'emit' in rule:lines.append(f'    row.event={literal(rule["emit"])}; frame.events.push(row.event);')
            lines.extend([f'    frame.pc={literal(n["one"])};','    return parentViolation(frame,args);'])
        lines.append('  }')
    lines+=['  default: throw Error("Unknown parent node: "+frame.pc);','}}']
    return '\n'.join(lines)


def generate(path,hub):
    sys.path.insert(0,str(hub/'scripts'))
    from drakon_compose import Composition
    from drakon_model import o_json_load
    group=Composition(path);m=group.parent;manifest=o_json_load(path)
    source={'manifest':manifest,'parentNodes':m.nodes,'parentModel':m.model}
    check_json(source)
    # Compile actual native child source using the already-verified #18
    # compiler, then expose fixed helper functions for the composed scheduler.
    child=compile_child((path.parent/manifest['groupPath']).resolve(),hub)+CHILD_EXPORTS
    runtime=RUNTIME.read_text()
    digest=hashlib.sha256((literal(source)+child+runtime).encode()).hexdigest()
    insertion,next_node=next((sid,n['one']) for sid,n in m.nodes.items() if n['type']=='insertion')
    spec={'parent':m.name,'groupName':group.group_name,'coordinator':group.group.root,
          'states':sorted(m.states),'workers':list(group.group.machines),
          'outputTypes':{k:d['type'] for k,d in group.exports.items()},'domains':group.domains,
          'inputs':m.inputs,'initial':m.initial,'start':m.start,'label':group.label,
          'insertion':insertion,'afterInsertion':next_node}
    export_lines=['function groupExports(e){const data={};']
    for k,d in group.exports.items():
        export_lines.append(f'  const v_{len(export_lines)}={expr(d["value"])};')
        v=f'v_{len(export_lines)-1}'
        export_lines.append(f'  requireCompose(type({v})==={literal(d["type"])},{literal(k)}+": group output type mismatch");own(data,{literal(k)},copy({v}));')
    export_lines.append('  checkJson(data);return data;}')
    parent='\n\n'.join(['// Generated native DRAKON composition v1. Do not edit.',
        '// Parent/child/runtime SHA-256: '+digest,runtime,'const spec='+value(spec)+';',
        parent_nodes(m),checks('checkParent',m.name,[('parent-invariants',m.invariants),('parent-post',m.post)]),
        '\n'.join(export_lines),''])
    return {'child.mjs':child.encode(),'composition.mjs':parent.encode()}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path);p.add_argument('output_dir',type=Path)
    p.add_argument('--check',action='store_true')
    p.add_argument('--hub',type=Path,default=Path(os.environ.get('DRAKONHUB_DIR',Path(__file__).resolve().parents[2]/'drakonhub')))
    a=p.parse_args()
    try:
        files=generate(a.manifest.resolve(),a.hub.resolve())
        if a.check:
            for name,data in files.items():
                if (a.output_dir/name).read_bytes()!=data:raise ValueError('Generated JavaScript drift: '+name)
        else:
            a.output_dir.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=a.output_dir) as d:
                for name,data in files.items():
                    file=Path(d)/name;file.write_bytes(data);subprocess.run(['node','--check',str(file)],check=True)
                for name in files:(Path(d)/name).replace(a.output_dir/name)
    except (ValueError,OSError,ImportError,TypeError,KeyError,IndexError,RecursionError,subprocess.CalledProcessError) as e:
        print(str(e),file=sys.stderr);return 2
    print('OK: '+str(a.output_dir));return 0


if __name__=='__main__':sys.exit(main())
