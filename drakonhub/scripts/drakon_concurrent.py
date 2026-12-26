#!/usr/bin/env python3
"""Finite synchronous-step concurrent DRAKON group (version 1)."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

from control_model import explore, key
from drakon_hierarchy import Machine, TYPES, GOTO, RETURN, require, object_field
from drakon_model import a_domain_get, a_inputs_get, b_boolean_check, m_value_get, o_json_load, v_expression_validate, v_fields_check


def references_events(expression):
    if isinstance(expression,str):
        return expression=='$events'
    if not isinstance(expression,list) or not expression or expression[0]=='lit':
        return False
    return any(references_events(arg) for arg in expression[1:])


class ConcurrentGroup:
    def __init__(self, path):
        path = Path(path).resolve()
        spec = o_json_load(path)
        v_fields_check(spec, ('version','coordinator','workers','domains','bindings','shared','resultReads','waitModes','invariants','post'), 'group')
        require(type(spec.get('version')) is int and spec['version']==1, 'Expected group version 1')
        workers = spec.get('workers')
        require(isinstance(workers,list) and 2<=len(workers)<=8, 'Specify 2..8 workers')
        self.root = spec.get('coordinator')
        names = [self.root,*workers]
        require(all(isinstance(n,str) and re.fullmatch(r'[a-z][a-z0-9_]*',n) for n in names) and len(set(names))==len(names), 'Unique machine names required')
        self.machines = {name:Machine(name,path.parent) for name in names}
        for m in self.machines.values():
            m.validate_reachability()
            require(not m.calls, f'{m.name}: nested calls are unsupported inside concurrent group')
            # Observation history belongs to verification, not an implicit
            # cross-machine messaging channel. Communication uses typed shared
            # inputs and explicitly bound resultReads only.
            executable=list(m.outputs.values())
            for rule in m.rules.values():
                executable.extend(rule.get('set',{}).values())
                if 'test' in rule: executable.append(rule['test'])
            require(not any(references_events(e) for e in executable), f'{m.name}: executable rules cannot read the event history')
        self.domains = object_field(spec,'domains')
        self.shared = object_field(spec,'shared')
        self.bindings = object_field(spec,'bindings')
        self.reads = object_field(spec,'resultReads')
        self.waits = object_field(spec,'waitModes')
        self.invariants = object_field(spec,'invariants')
        self.post = object_field(spec,'post')
        require(bool(self.invariants) and bool(self.post), 'Independent group invariants and post required')
        require(set(self.bindings)==set(names) and set(self.reads)<=set(names) and set(self.waits)<=set(names), 'Unknown/missing actor binding')
        slots = set()
        for alias, definition in self.shared.items():
            v_fields_check(definition,('owner','slot'),alias)
            owner, slot = definition.get('owner'),definition.get('slot')
            require(owner in self.machines and slot in self.machines[owner].initial and (owner,slot) not in slots, f'{alias}: shared slot must have one declared owner/local data')
            slots.add((owner,slot))
        used_domains = set()
        for name,m in self.machines.items():
            bindings = object_field(self.bindings,name)
            require(set(bindings)==set(m.inputs), f'{name}: bindings must match inputs')
            for arg,b in bindings.items():
                v_fields_check(b,('input','shared'),arg)
                require(len(b)==1, f'{name}/{arg}: choose input or shared')
                expected = TYPES[m.inputs[arg]]
                if 'shared' in b:
                    require(b['shared'] in self.shared, f'{name}/{arg}: unknown shared slot')
                    owner,slot = (self.shared[b['shared']][k] for k in ('owner','slot'))
                    require(type(self.machines[owner].initial[slot]) is expected, f'{name}/{arg}: shared type mismatch')
                else:
                    source = b.get('input')
                    require(source in self.domains, f'{name}/{arg}: unknown domain')
                    used_domains.add(source)
                    domain = self.domains[source]
                    if isinstance(domain,list):
                        require(bool(domain) and all(type(x) is expected for x in domain), f'{name}/{arg}: input domain type mismatch')
                    else:
                        require(expected is list, f'{name}/{arg}: alphabet requires list input')
                        next(a_domain_get(domain))
            read = self.reads.get(name,[])
            wait = self.waits.get(name,[])
            require(isinstance(read,list) and len(set(read))==len(read) and set(read)<=set(names)-{name}, f'{name}: invalid resultReads')
            require(isinstance(wait,list) and len(set(wait))==len(wait) and set(wait)<=m.states-m.terminal_modes, f'{name}: invalid waitModes')
        require(used_domains==set(self.domains), 'Unused input domain')
        for expr in [*self.invariants.values(),*self.post.values()]:
            v_expression_validate(expr,{'control','data','shared','results','events','input'})
        json.dumps(spec,allow_nan=False)

    def refresh_shared(self,state):
        state['shared'] = {alias:deepcopy(state['data'][b['owner']][b['slot']]) for alias,b in self.shared.items()}

    def initial(self,args):
        require(isinstance(args,dict) and set(args)==set(self.domains),'Input keys must match domains')
        state = dict(control={n:m.start for n,m in self.machines.items()},
                     data={n:deepcopy(m.initial) for n,m in self.machines.items()}, results={}, events=[])
        self.refresh_shared(state)
        for name,m in self.machines.items():
            for arg,b in self.bindings[name].items():
                if 'input' in b:
                    require(type(args[b['input']]) is TYPES[m.inputs[arg]],f'{name}/{arg}: invalid input type')
        json.dumps(args,allow_nan=False)
        return state

    def env(self,state,args,name,snapshot=None):
        inputs = {}
        shared = state['shared'] if snapshot is None else snapshot
        for arg,b in self.bindings[name].items():
            inputs[arg] = args[b['input']] if 'input' in b else shared[b['shared']]
        return dict(inputs,**state['data'][name],mode=state['control'][name],
                    results={n:state['results'][n] for n in self.reads.get(name,[]) if n in state['results']},
                    events=state['events'])

    def terminal(self,state):
        return set(state['results'])==set(self.machines)

    def property_failure(self,state,args):
        def test(properties,environment,actor,group):
            for name,e in properties.items():
                if not b_boolean_check(m_value_get(e,environment)):
                    return dict(actor=actor,group=group,property=name)
        for actor,m in self.machines.items():
            p=test(m.invariants,self.env(state,args,actor),actor,'invariants')
            if p:return p
            if actor in state['results']:
                p=test(m.post,self.env(state,args,actor),actor,'post')
                if p:return p
        environment=dict(state,input=args)
        p=test(self.invariants,environment,self.root,'group-invariants')
        if p:return p
        if self.terminal(state):
            return test(self.post,environment,self.root,'group-post')
        return None

    def transition(self,state,args,name):
        """Evaluate a complete finite handler in an isolated scratch snapshot.

        Shared reads are fixed at step entry; local writes/events are visible
        only within scratch until goto/return. No partially committed writes.
        """
        if name in state['results']:
            return None
        m=self.machines[name]; target=deepcopy(state)
        mode=state['control'][name]; node_id=m.entries[mode]; records=[]
        while True:
            n=m.nodes[node_id]; kind=n['type']; label=n.get('content','')
            row=dict(node=node_id,type=kind,text=label);records.append(row)
            e=self.env(target,args,name,state['shared'])
            if kind=='question':
                yes=b_boolean_check(m_value_get(m.rules[label]['test'],e))
                row['answer']='да' if yes else 'нет'
                node_id=n['one' if int(yes)==n['flag1'] else 'two']
            elif label.startswith(GOTO):
                next_mode=label[len(GOTO):];row['target']=next_mode
                target['control'][name]=next_mode
                break
            elif label.startswith(RETURN):
                result=label[len(RETURN):];row['outcome']=result
                target['results'][name]=dict(outcome=result,data={k:deepcopy(m_value_get(v,e)) for k,v in m.outputs.items()})
                break
            else:
                rule=m.rules[label]
                patch={k:deepcopy(m_value_get(v,e)) for k,v in object_field(rule,'set').items()}
                for k,v in patch.items():
                    require(type(v) is type(m.initial[k]),f'{name}/{label}: changed local data type {k}')
                target['data'][name].update(patch)
                if 'emit' in rule:
                    target['events'].append(rule['emit']);row['event']=rule['emit']
                node_id=n['one']
        self.refresh_shared(target)
        # Explicit waiting is a no-op, not an infinite scheduler transition.
        # Unmarked self-loops remain real edges and are detected by cycle search.
        if mode in self.waits.get(name,[]) and key(target)==key(state):
            return None
        return target,records

    def successors(self,state,args):
        for name in self.machines:
            step=self.transition(state,args,name)
            if step is not None:
                yield name+':'+state['control'][name],step[0]

    def replay(self,args,trace):
        state=self.initial(args);detail=[]
        for label in trace:
            require(self.property_failure(state,args) is None,'Cannot continue replay after a violation')
            require(isinstance(label,str) and ':' in label,'Invalid transition ID')
            name,mode=label.split(':',1)
            require(name in self.machines and state['control'][name]==mode,'Disabled transition: '+label)
            step=self.transition(state,args,name)
            require(step is not None,'Disabled transition: '+label)
            target,records=step
            detail.append(dict(actor=name,mode=mode,nodes=records,before=state,after=target))
            state=target
        return dict(input=args,trace=trace,steps=detail,state=state,violation=self.property_failure(state,args))

    def check(self,max_runs=1000,max_configs=10000,*,coverage=False,require_coverage=False):
        require(type(max_runs) is int and max_runs>=1,'max-runs must be positive')
        require(type(max_configs) is int and max_configs>=1,'max-configs must be positive')
        runs=configs=transitions=0;outcomes={};examples={}
        collect=coverage or require_coverage
        witnesses={name:{} for name in self.machines} if collect else None
        def coverage_fields(complete):
            if not collect:return {}
            unobserved={name:sorted(m.states-set(witnesses[name])) for name,m in self.machines.items()}
            fields=dict(coverage_complete=complete,witnesses=witnesses,unobserved=unobserved)
            if complete:fields['unreachable']=deepcopy(unobserved)
            return fields
        for args in a_inputs_get(self.domains):
            if runs>=max_runs:
                return dict(status='incomplete',limit='max-runs',runs=runs,configs=configs,transitions=transitions,outcomes=outcomes,**coverage_fields(False))
            runs+=1
            def observe(state,trace):
                for name,mode in state['control'].items():
                    witnesses[name].setdefault(mode,dict(input=deepcopy(args),trace=list(trace)))
            report=explore(self.initial(args),lambda s:self.successors(s,args),self.terminal,
                           lambda s:self.property_failure(s,args) is None,max_configs,observe=observe if collect else None)
            configs+=report['visited'];transitions+=report['transitions']
            if report['status']!='safe':
                result=dict(status=report['status'],runs=runs,configs=configs,transitions=transitions,input=args,report=report,**coverage_fields(False))
                if 'trace' in report:
                    result['counterexample']=self.replay(args,report['trace'])
                return result
            for end in report['outcomes']:
                outcome=end['results'][self.root]['outcome']
                outcomes[outcome]=outcomes.get(outcome,0)+1
                examples.setdefault(outcome,end)
        reach=coverage_fields(True)
        status='unreachable' if require_coverage and any(reach['unreachable'].values()) else 'safe'
        return dict(status=status,runs=runs,configs=configs,transitions=transitions,outcomes=outcomes,examples=examples,**reach)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    for command in ('validate','check','replay'):
        a=sub.add_parser(command);a.add_argument('manifest')
        if command=='check':
            a.add_argument('--max-runs',type=int,default=1000);a.add_argument('--max-configs',type=int,default=10000)
            a.add_argument('--coverage',action='store_true',help='include reachable mode witnesses')
            a.add_argument('--require-coverage',action='store_true',help='fail on proven unreachable modes after complete safe exploration')
        if command=='replay':a.add_argument('counterexample')
    args=p.parse_args()
    try:
        h=ConcurrentGroup(args.manifest)
        if args.command=='validate':
            result=dict(status='ok',coordinator=h.root,machines={n:sorted(m.states) for n,m in h.machines.items()})
        elif args.command=='check':
            result=h.check(args.max_runs,args.max_configs,coverage=args.coverage,require_coverage=args.require_coverage)
        else:
            evidence=o_json_load(args.counterexample)
            evidence=evidence.get('counterexample',evidence)
            result=dict(status='ok',**h.replay(evidence['input'],evidence['trace']))
    except (ValueError,OSError,KeyError,TypeError,IndexError,RecursionError) as err:
        result=dict(status='error',message=str(err))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return {'ok':0,'safe':0,'violation':1,'deadlock':1,'cycle':1,'unreachable':1,'error':2,'incomplete':3}[result['status']]


if __name__=='__main__':
    sys.exit(main())
