#!/usr/bin/env python3
"""Opt-in composition v1: a native parent invokes one finite concurrent group."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

from control_model import explore,key
from drakon_hierarchy import Machine,Hierarchy,TYPES,GOTO,RETURN,require,object_field
from drakon_concurrent import ConcurrentGroup
from drakon_model import a_domain_get,a_inputs_get,b_boolean_check,m_value_get,o_json_load,v_expression_validate,v_fields_check


class Exhausted(Exception): pass


class Budget:
    def __init__(self,limit):
        require(type(limit) is int and limit>=1,'max-work must be positive')
        self.limit=limit;self.used=0

    @property
    def left(self):return self.limit-self.used

    def take(self,n=1):
        if n>self.left:raise Exhausted()
        self.used+=n


def confined(base,raw,kind):
    require(isinstance(raw,str) and bool(raw) and not Path(raw).is_absolute(),f'{kind}: relative path required')
    p=(base/raw).resolve()
    require(p.is_relative_to(base),f'{kind}: path escapes composition directory')
    return p


class Composition:
    def __init__(self,path):
        path=Path(path).resolve();spec=o_json_load(path)
        v_fields_check(spec,('version','parent','parentDir','groupName','groupPath','domains','outputs'),'composition')
        require(type(spec.get('version')) is int and spec['version']==1,'Expected composition version 1')
        parent,group_name=spec.get('parent'),spec.get('groupName')
        require(all(isinstance(n,str) and re.fullmatch(r'[a-z][a-z0-9_]*',n) for n in (parent,group_name)) and parent!=group_name,'Unique parent/groupName required')
        self.parent=Machine(parent,confined(path.parent,spec.get('parentDir'),'parentDir'))
        self.parent.validate_reachability()
        self.group_name=group_name
        self.group=ConcurrentGroup(confined(path.parent,spec.get('groupPath'),'groupPath'))
        self.domains=object_field(spec,'domains')
        require(set(self.domains)==set(self.parent.inputs),'domains must match parent inputs')
        for name,d in self.domains.items():
            expected=TYPES[self.parent.inputs[name]]
            if isinstance(d,list):
                require(bool(d) and all(type(v) is expected for v in d),f'{name}: invalid domain type')
            else:
                require(expected is list,f'{name}: alphabet requires list input');next(a_domain_get(d))
        calls=self.parent.calls
        require(len(calls)==1,'Exactly one group insertion contract required')
        self.label,self.call=next(iter(calls.items()))
        require(self.call['machine']==group_name and set(self.call.get('args',{}))==set(self.group.domains),'Group call must bind its exact input keys')
        insertions=[n for n in self.parent.nodes.values() if n['type']=='insertion']
        require(len(insertions)==1,'Exactly one native insertion node required')
        # Locate the call mode in the actual graph. A cycle through it would
        # cause repeated activation, which is deliberately outside v1.
        modes=[]
        for mode,entry in self.parent.entries.items():
            todo=[entry];seen=set()
            while todo:
                n_id=todo.pop()
                if n_id in seen:continue
                seen.add(n_id);n=self.parent.nodes[n_id]
                if n['type']=='insertion':modes.append(mode)
                if n['type']=='question':todo.extend([n['one'],n['two']])
                elif n['type'] in ('action','insertion') and not n.get('content','').startswith((GOTO,RETURN)):
                    todo.append(n['one'])
        require(len(modes)==1,'Insertion must belong to exactly one mode')
        call_mode=modes[0];todo=list(self.parent.edges[call_mode]);seen=set()
        while todo:
            mode=todo.pop()
            require(mode!=call_mode,'Repeated group activation is unsupported in v1')
            if mode not in seen:seen.add(mode);todo.extend(self.parent.edges[mode])
        self.exports=object_field(spec,'outputs')
        for name,definition in self.exports.items():
            v_fields_check(definition,('type','value'),name)
            require(name.isidentifier() and definition.get('type') in TYPES and 'value' in definition,f'{name}: typed output required')
            v_expression_validate(definition['value'],{'results','shared','input'})
        json.dumps(spec,allow_nan=False)

    def parent_initial(self,args):
        Hierarchy.check_inputs(self.parent,args)
        json.dumps(args,allow_nan=False)
        return dict(mode=self.parent.start,data=deepcopy(self.parent.initial),results={},events=[],trace=[],pc=None)

    def env(self,frame,args,events=None):
        return dict(args,**frame['data'],mode=frame['mode'],results=frame['results'],
                    events=frame['events'] if events is None else events)

    def parent_failure(self,frame,args,group='invariants',events=None):
        for name,expression in getattr(self.parent,group).items():
            if not b_boolean_check(m_value_get(expression,self.env(frame,args,events))):
                return dict(actor=self.parent.name,group='parent-'+group,property=name)
        return None

    def record(self,frame,budget,kind,**extra):
        budget.take();row=dict(machine=self.parent.name,mode=frame['mode'],kind=kind,**extra)
        frame['trace'].append(row);return row

    def drive(self,frame,args,budget):
        """Run deterministic parent nodes only until insertion/finish/failure."""
        if not frame['trace']:
            self.record(frame,budget,'enter')
            failed=self.parent_failure(frame,args)
            if failed:return dict(status='violation',violation=failed)
        while True:
            if frame['pc'] is None:
                self.record(frame,budget,'dispatch');frame['pc']=self.parent.entries[frame['mode']]
            node_id=frame['pc'];n=self.parent.nodes[node_id];kind=n['type'];label=n.get('content','')
            row=self.record(frame,budget,kind,node=node_id,text=label)
            e=self.env(frame,args)
            if kind=='question':
                yes=b_boolean_check(m_value_get(self.parent.rules[label]['test'],e));row['answer']='да' if yes else 'нет'
                frame['pc']=n['one' if int(yes)==n['flag1'] else 'two'];continue
            if kind=='insertion':
                require(label not in frame['results'],'Repeated group activation is unsupported')
                call_args={k:deepcopy(m_value_get(v,e)) for k,v in self.call.get('args',{}).items()}
                return dict(status='group',args=call_args)
            if label.startswith(GOTO):
                row['target']=label[len(GOTO):];frame['mode']=row['target'];frame['pc']=None
            elif label.startswith(RETURN):
                failed=self.parent_failure(frame,args,'post')
                if failed:return dict(status='violation',violation=failed)
                outcome=label[len(RETURN):];data={k:deepcopy(m_value_get(v,e)) for k,v in self.parent.outputs.items()}
                row['result']=outcome;return dict(status='ok',outcome=outcome,data=data)
            else:
                rule=self.parent.rules[label]
                patch={k:deepcopy(m_value_get(v,e)) for k,v in rule.get('set',{}).items()}
                for k,v in patch.items():
                    require(type(v) is type(self.parent.initial[k]),f'{k}: changed parent data type')
                frame['data'].update(patch)
                if 'emit' in rule:frame['events'].append(rule['emit']);row['event']=rule['emit']
                frame['pc']=n['one']
            failed=self.parent_failure(frame,args)
            if failed:return dict(status='violation',violation=failed)

    def child_failure(self,frame,args,child_args,state):
        return self.group.property_failure(state,child_args) or self.parent_failure(frame,args,events=frame['events']+state['events'])

    def child_witness(self,frame,args,child_args,schedule):
        witness=self.group.replay(child_args,schedule)
        witness['parent_waiting']=deepcopy({k:frame[k] for k in ('mode','data','results','events')})
        states=[self.group.initial(child_args)]+[step['after'] for step in witness['steps']]
        seen={};cycle_at=None
        for i,state in enumerate(states):
            failure=self.child_failure(frame,args,child_args,state)
            if failure:
                require(i==len(states)-1,'Cannot continue schedule beyond violation')
                return witness,dict(status='violation',violation=failure)
            fingerprint=key(state)
            if fingerprint in seen and i==len(states)-1:cycle_at=seen[fingerprint]
            seen.setdefault(fingerprint,i)
        state=witness['state']
        if self.group.terminal(state):return witness,dict(status='ok')
        if cycle_at is not None:return witness,dict(status='cycle',cycle_start=cycle_at)
        if not list(self.group.successors(state,child_args)):return witness,dict(status='deadlock')
        return witness,dict(status='incomplete',limit='schedule-ended')

    def resume(self,frame,args,child,budget):
        state=child['state'];require(self.group.terminal(state),'Group must finish before parent resumes')
        data={}
        for name,definition in self.exports.items():
            v=deepcopy(m_value_get(definition['value'],dict(results=state['results'],shared=state['shared'],input=child['input'])))
            require(type(v) is TYPES[definition['type']],f'{name}: group output type mismatch');data[name]=v
        result=dict(outcome=state['results'][self.group.root]['outcome'],data=data)
        self.record(frame,budget,'child_return',node=frame['pc'],child=self.label,outcome=result['outcome'])
        frame['events'].extend(state['events']);frame['results'][self.label]=result
        frame['pc']=self.parent.nodes[frame['pc']]['one']
        failed=self.parent_failure(frame,args)
        return dict(status='violation',violation=failed) if failed else self.drive(frame,args,budget)

    def route(self,frame,args,result,schedule=None,child=None):
        return dict(input=args,schedule=schedule,trace=frame['trace'],events=frame['events'],
                    parent={k:frame[k] for k in ('mode','data','results')},child=child,**result)

    def replay(self,args,schedule,max_work=10000):
        require(isinstance(schedule,list),'A concrete schedule array is required')
        budget=Budget(max_work);frame=self.parent_initial(args);child=None
        try:
            phase=self.drive(frame,args,budget)
            if phase['status']!='group':
                require(not schedule,'Parent never invoked group')
                return self.route(frame,args,phase,schedule)
            budget.take(1+len(schedule))
            child,phase_result=self.child_witness(frame,args,phase['args'],schedule)
            if phase_result['status']!='ok':
                frame['events'].extend(child['state']['events'])
                return self.route(frame,args,phase_result,schedule,child)
            return self.route(frame,args,self.resume(frame,args,child,budget),schedule,child)
        except Exhausted:
            return self.route(frame,args,dict(status='incomplete',limit='max-work'),schedule,child)

    def check(self,max_runs=1000,max_work=10000):
        require(type(max_runs) is int and max_runs>=1,'max-runs must be positive')
        budget=Budget(max_work);runs=configs=transitions=continuations=0;outcomes={};examples={}
        def summary(status,**extra):
            return dict(status=status,runs=runs,work=budget.used,configs=configs,transitions=transitions,
                        continuations=continuations,outcomes=outcomes,**extra)
        def accept(route):
            nonlocal continuations
            continuations+=1
            outcome=route['outcome'];outcomes[outcome]=outcomes.get(outcome,0)+1
            examples.setdefault(outcome,route)
        for args in a_inputs_get(self.domains):
            if runs>=max_runs:return summary('incomplete',limit='max-runs')
            runs+=1;frame=self.parent_initial(args)
            current=frame;current_schedule=None;current_child=None
            try:
                phase=self.drive(frame,args,budget)
                if phase['status']!='group':
                    route=self.route(frame,args,phase,[])
                    if phase['status']!='ok':return summary(phase['status'],counterexample=route)
                    accept(route);continue
                child_args=phase['args']
                if budget.left<1:raise Exhausted()
                report=explore(self.group.initial(child_args),lambda s:self.group.successors(s,child_args),
                    self.group.terminal,lambda s:self.child_failure(frame,args,child_args,s) is None,
                    budget.left,collect_terminal_traces=True)
                budget.take(report['visited']);configs+=report['visited'];transitions+=report['transitions']
                if report['status']!='safe':
                    if 'trace' in report:
                        child,failure=self.child_witness(frame,args,child_args,report['trace'])
                        frame['events'].extend(child['state']['events'])
                        return summary(failure['status'],counterexample=self.route(frame,args,failure,report['trace'],child))
                    return summary('incomplete',limit='max-work',prefix=self.route(frame,args,dict(status='incomplete',limit='max-work')))
                require(len(report['outcomes'])==len(report['terminal_traces']),'Missing terminal witness')
                for terminal,schedule in zip(report['outcomes'],report['terminal_traces']):
                    branch=deepcopy(frame);current=branch;current_schedule=schedule;current_child=None
                    child,child_status=self.child_witness(branch,args,child_args,schedule)
                    require(child_status['status']=='ok' and child['state']==terminal,'Terminal witness differs from exploration')
                    current_child=child
                    result=self.resume(branch,args,child,budget)
                    route=self.route(branch,args,result,schedule,child)
                    if result['status']!='ok':return summary(result['status'],counterexample=route)
                    accept(route)
            except Exhausted:
                return summary('incomplete',limit='max-work',prefix=self.route(current,args,dict(status='incomplete',limit='max-work'),current_schedule,current_child))
        return summary('safe',examples=examples)


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    for command in ('validate','check','replay'):
        a=sub.add_parser(command);a.add_argument('manifest')
        if command=='check':a.add_argument('--max-runs',type=int,default=1000)
        if command!='validate':a.add_argument('--max-work',type=int,default=10000)
        if command=='replay':a.add_argument('evidence')
    args=p.parse_args()
    try:
        h=Composition(args.manifest)
        if args.command=='validate':result=dict(status='ok',parent=h.parent.name,group=h.group_name,states=sorted(h.parent.states),workers=list(h.group.machines),outputs={k:v['type'] for k,v in h.exports.items()})
        elif args.command=='check':result=h.check(args.max_runs,args.max_work)
        else:
            evidence=o_json_load(args.evidence);evidence=evidence.get('counterexample',evidence)
            result=h.replay(evidence['input'],evidence['schedule'],args.max_work)
    except (ValueError,OSError,KeyError,TypeError,IndexError,RecursionError) as err:result=dict(status='error',message=str(err))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return {'ok':0,'safe':0,'violation':1,'deadlock':1,'cycle':1,'error':2,'incomplete':3}[result['status']]


if __name__=='__main__':sys.exit(main())
