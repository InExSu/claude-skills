#!/usr/bin/env python3
"""Independent concurrent acceptance, full edge replay and generator drift."""
from collections import deque
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
HUB=HERE.parents[2]/'drakonhub'
EXAMPLE=HUB/'examples'/'concurrent-order'
COMPILER=HERE.parents[1]/'scripts'/'compile_concurrent_js.py'
sys.path.insert(0,str(HUB/'scripts'))
from control_model import key
from drakon_concurrent import ConcurrentGroup
from drakon_format import build_diagram,parse_dsl,save_doc


class Verify(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name);self.source=self.folder/'source'
        shutil.copytree(EXAMPLE,self.source);self.manifest=self.source/'group.json'
        self.js=self.folder/'generated'/'group.mjs'
        shutil.copyfile(HERE/'cli.mjs',self.folder/'cli.mjs')

    def compile(self,check=False):
        return subprocess.run([sys.executable,str(COMPILER),str(self.manifest),str(self.js)]+(['--check'] if check else []),capture_output=True,text=True,timeout=40)

    def build(self):
        proc=self.compile();self.assertEqual(proc.returncode,0,proc.stderr)

    def cli(self,cmd,*options,data=None,raw=None,code=0):
        if raw is None and data is not None: raw=json.dumps(data,ensure_ascii=False)
        proc=subprocess.run(['node',str(self.folder/'cli.mjs'),cmd,*map(str,options)],input=raw,capture_output=True,text=True,timeout=40)
        self.assertEqual(proc.returncode,code,proc.stdout+proc.stderr)
        return json.loads(proc.stdout)

    def change(self,path,fun):
        obj=json.loads(path.read_text());fun(obj);path.write_text(json.dumps(obj,ensure_ascii=False))

    def model(self,name,fun):
        self.change(self.source/(name+'.model.json'),fun)

    def scheme(self,name,fun):
        p=self.source/(name+'.dsl');text=fun(p.read_text());p.write_text(text)
        save_doc(build_diagram(parse_dsl(text)),self.source/(name+'.drakon'))

    def assert_report(self,code=0,options=(),kwargs=None):
        h=ConcurrentGroup(self.manifest)
        report=h.check(**(kwargs or {}))
        actual=self.cli('check',*options,code=code)
        self.assertEqual(actual,report)
        if 'counterexample' in report:
            repeated=self.cli('replay',data=actual)
            self.assertEqual(repeated,dict(status='ok',**report['counterexample']))
        return actual

    def test_all_reachable_edges_through_real_cli(self):
        self.build();h=ConcurrentGroup(self.manifest)
        self.assertEqual(self.cli('validate'),{'status':'ok','coordinator':'order','machines':{
            'order':['CANCELLED','COMPENSATE','SHIP','SHIPPED','WAIT'],
            'stock':['CHECK','REJECTED','RESERVED'],'payment':['ATTEMPT','FAILED','PAID']}})
        report=self.assert_report()
        self.assertEqual((report['runs'],report['configs'],report['transitions'],report['outcomes']),
                         (8,169,208,{'cancelled':10,'shipped':5}))
        edges=configs=terminals=steps=0
        for available in (False,True):
            for responses in ([],[True],[False,True],[False,False]):
                args={'available':available,'responses':responses}
                initial=h.initial(args);queue=deque([(initial,[])])
                seen={key(initial)}
                while queue:
                    state,trace=queue.popleft()
                    if h.terminal(state):
                        terminals+=1;paid=any(responses[:2]);success=available and paid
                        events=state['events']
                        # Requirements are independent of the scheduler/JS.
                        self.assertEqual(state['results']['order']['outcome'],'shipped' if success else 'cancelled')
                        self.assertEqual(events.count('attempt'),1 if responses and responses[0] else 2)
                        for event,wanted in [('reserve',available),('paid',paid),('ship',success),
                            ('release',available and not success),('refund',paid and not success)]:
                            self.assertEqual(events.count(event),int(wanted))
                        if success:
                            self.assertGreater(events.index('ship'),events.index('reserve'))
                            self.assertGreater(events.index('ship'),events.index('paid'))
                        continue
                    for label,target in h.successors(state,args):
                        path=trace+[label];edges+=1;steps+=len(path)
                        expected=h.replay(args,path)
                        actual=self.cli('replay',data={'input':args,'trace':path})
                        self.assertEqual(actual,dict(status='ok',**expected))
                        self.assertEqual(actual['state'],target)
                        fingerprint=key(target)
                        if fingerprint not in seen:
                            seen.add(fingerprint);queue.append((target,path))
                configs+=len(seen)
        self.assertEqual((configs,edges,terminals),(169,208,15))
        print(f'{configs} configurations, {edges} reachable edges, {steps} full before/after steps replayed through Node CLI; {terminals} terminal configs')

    def test_lazy_alphabet_domain(self):
        self.change(self.manifest,lambda m:m['domains'].update(responses={'alphabet':[False,True],'maxLength':2}))
        self.build()
        result=self.assert_report()
        self.assertEqual((result['status'],result['runs']),('safe',14))
        self.assertEqual(self.assert_report(code=3,options=('--max-runs',1),kwargs={'max_runs':1})['status'],'incomplete')

    def test_every_actor_enabled_disabled_and_immutable(self):
        self.build();h=ConcurrentGroup(self.manifest)
        rows=[];expected=[];enabled=disabled=0
        for available in (False,True):
            for responses in ([],[True],[False,True],[False,False]):
                args={'available':available,'responses':responses};initial=h.initial(args)
                queue=deque([initial]);seen={key(initial)}
                while queue:
                    state=queue.popleft();before=copy.deepcopy(state);original_args=copy.deepcopy(args)
                    rows.append(dict(state=state,input=args,names=list(h.machines)))
                    results=[]
                    for name in h.machines:
                        step=h.transition(state,args,name)
                        self.assertEqual(state,before);self.assertEqual(args,original_args)
                        if step is None:
                            disabled+=1;results.append(None);continue
                        enabled+=1;target,records=step
                        results.append({'target':target,'records':records})
                        k=key(target)
                        if k not in seen:seen.add(k);queue.append(target)
                    expected.append(results)
        # The public advance API is exercised directly, even when the actor
        # is disabled. Freeze the complete input/state to fail any writes.
        runner="""import {advance} from './generated/group.mjs';
let raw='';for await(const chunk of process.stdin)raw+=chunk;
const freeze=x=>{if(x&&typeof x==='object'){for(const v of Object.values(x))freeze(v);Object.freeze(x);}return x;};
const result=JSON.parse(raw).map(r=>{
    const state=freeze(r.state),input=freeze(r.input);
    const before=JSON.stringify([state,input]);
    const values=r.names.map(name=>{
        const result=advance(state,input,name);
        if(JSON.stringify([state,input])!==before)throw Error('input/config changed');
        return result;
    });
    return values;
});
console.log(JSON.stringify(result));"""
        p=subprocess.run(['node','--input-type=module','-e',runner],cwd=self.folder,input=json.dumps(rows),
                         capture_output=True,text=True,timeout=40,check=True)
        self.assertEqual(json.loads(p.stdout),expected)
        self.assertEqual((len(rows),enabled,disabled),(169,208,299))
        print('507 direct actor calls: 208 enabled, 299 disabled; inputs/configs immutable')

    def test_optional_coverage_parity_and_witnesses(self):
        self.build()
        report=self.assert_report(options=('--coverage',),kwargs={'coverage':True})
        self.assertTrue(report['coverage_complete'])
        self.assertEqual(sum(len(modes) for modes in report['witnesses'].values()),11)
        h=ConcurrentGroup(self.manifest)
        for actor,modes in report['witnesses'].items():
            for mode,witness in modes.items():
                actual=self.cli('replay',data=witness)
                self.assertEqual(actual,dict(status='ok',**h.replay(witness['input'],witness['trace'])))
                self.assertEqual(actual['state']['control'][actor],mode)
        self.assertEqual(self.assert_report(options=('--require-coverage',),kwargs={'require_coverage':True}),report)
        self.change(self.manifest,lambda m:m['domains'].update(available=[False]))
        self.build();restricted=self.assert_report(options=('--coverage',),kwargs={'coverage':True})
        self.assertEqual(restricted['status'],'safe')
        self.assertEqual(restricted['unreachable'],{'order':['SHIP','SHIPPED'],'stock':['RESERVED'],'payment':[]})
        strict=self.assert_report(code=1,options=('--require-coverage',),kwargs={'require_coverage':True})
        self.assertEqual(strict,{**restricted,'status':'unreachable'})
        for flag,kwargs in [('--max-configs',{'max_configs':1}),('--max-runs',{'max_runs':1})]:
            partial=self.assert_report(code=3,options=(flag,1,'--require-coverage'),kwargs={**kwargs,'require_coverage':True})
            self.assertFalse(partial['coverage_complete']);self.assertNotIn('unreachable',partial)
        self.scheme('order',lambda s:s.replace('Переход: WAIT','Переход: SHIP'))
        self.build();bad=self.assert_report(code=1,options=('--require-coverage',),kwargs={'require_coverage':True})
        self.assertEqual(bad['status'],'violation')
        self.assertFalse(bad['coverage_complete']);self.assertNotIn('unreachable',bad)
        for mutation in ('deadlock','cycle'):
            for ext in ('dsl','drakon','model.json'):
                shutil.copy2(EXAMPLE/('order.'+ext),self.source/('order.'+ext))
            shutil.copy2(EXAMPLE/'group.json',self.manifest)
            if mutation=='deadlock':
                self.model('order',lambda m:m['rules']['Оба результата получены?'].update(test=False))
            else:self.change(self.manifest,lambda m:m.update(waitModes={}))
            self.build()
            bad=self.assert_report(code=1,options=('--require-coverage',),kwargs={'require_coverage':True})
            self.assertEqual(bad['status'],mutation)
            self.assertFalse(bad['coverage_complete']);self.assertNotIn('unreachable',bad)

    def test_both_completion_orders(self):
        self.build();args={'available':True,'responses':[True]};h=ConcurrentGroup(self.manifest)
        a=['stock:CHECK','stock:RESERVED'];b=['payment:ATTEMPT','payment:PAID']
        tail=['order:WAIT','order:SHIP','order:SHIPPED']
        for trace,events in [(a+b+tail,['reserve','attempt','paid','ship']),(b+a+tail,['attempt','paid','reserve','ship'])]:
            actual=self.cli('replay',data={'input':args,'trace':trace})
            self.assertEqual(actual,dict(status='ok',**h.replay(args,trace)))
            self.assertEqual(actual['state']['events'],events)
            self.assertEqual(actual['steps'][0]['before']['results'],{})
            self.assertEqual(actual['steps'][0]['after']['results'],{})
        self.assertEqual(self.cli('replay',data={'input':args,'trace':['order:WAIT']},code=2)['status'],'error')

    def test_real_scheme_race_mutation(self):
        self.build()
        self.scheme('order',lambda s:s.replace('Переход: WAIT','Переход: SHIP'))
        self.assertNotEqual(self.compile(check=True).returncode,0)
        self.build();result=self.assert_report(code=1)
        self.assertEqual(result['status'],'violation')
        self.assertEqual(result['counterexample']['trace'],['order:WAIT','order:SHIP'])
        self.assertEqual(result['counterexample']['state']['events'],['ship'])

    def test_compensation_mutation(self):
        self.model('order',lambda m:m['rules']['Вернуть деньги'].update({'set':{'refunded':False}}))
        self.build();bad=self.assert_report(code=1)
        self.assertEqual(bad['status'],'violation')
        self.assertIn('refund',bad['counterexample']['state']['events'])
        self.assertFalse(bad['counterexample']['state']['shared']['refunded'])

    def test_limits_cycle_deadlock(self):
        self.build()
        for flag,kwargs in [('--max-configs',{'max_configs':1}),('--max-runs',{'max_runs':1})]:
            self.assertEqual(self.assert_report(code=3,options=(flag,1),kwargs=kwargs)['status'],'incomplete')
        self.model('order',lambda m:m['rules']['Оба результата получены?'].update(test=False))
        self.build();self.assertEqual(self.assert_report(code=1)['status'],'deadlock')
        shutil.copy2(EXAMPLE/'order.model.json',self.source/'order.model.json')
        self.change(self.manifest,lambda m:m.update(waitModes={}))
        self.build();cycle=self.assert_report(code=1)
        self.assertEqual(cycle['status'],'cycle')
        ce=cycle['counterexample']
        cut=self.cli('replay',data={'input':ce['input'],'trace':ce['trace'][:cycle['report']['cycle_start']]})
        self.assertEqual(cut['state'],ce['state'])

    def test_lexical_and_input_types(self):
        self.build()
        for raw in [
            '{"input":{"available":true,"responses":[1.0]},"trace":[]}',
            '{"input":{"available":true,"responses":[1e0]},"trace":[]}',
            '{"input":{"available":true,"responses":[9007199254740992]},"trace":[]}',
            '{"input":{"available":true,"responses":[9007199254740993]},"trace":[]}',
            '{"input":{"available":true,"available":false,"responses":[]},"trace":[]}',
            '{"input":{"available":1,"responses":[]},"trace":[]}',
        ]:
            self.assertEqual(self.cli('replay',raw=raw,code=2)['status'],'error')
        raw=json.dumps({'input':{'available':False,'responses':['text 1.0','escaped " 2e3',r'\ 4.0']},'trace':[]})
        self.assertEqual(self.cli('replay',raw=raw)['status'],'ok')

    def test_numeric_expression_and_atomic_failure(self):
        # Reused helpers: exact Unicode length, object key order, boolean != int.
        self.model('payment',lambda m:m['rules']['Платёж подтверждён?'].update(test=['and',
            ['eq',['len','🐉'],1],['eq',['lit',{'a':1,'b':False}],['lit',{'b':False,'a':1}]],['ne',False,0]]))
        self.build();self.assert_report()
        # Private scratch receives an attempt before guard error; input state remains unchanged.
        self.model('payment',lambda m:m['rules']['Платёж подтверждён?'].update(test=1))
        self.build();self.assertEqual(self.cli('check',code=2)['status'],'error')
        js='''import {initial,advance} from './generated/group.mjs';
const args={available:true,responses:[true]},s=initial(args),before=JSON.stringify(s);
let failed=false;try{advance(s,args,'payment')}catch{failed=true}
console.log(JSON.stringify({failed,unchanged:JSON.stringify(s)===before}));'''
        p=subprocess.run(['node','--input-type=module','-e',js],cwd=self.folder,capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(p.stdout),{'failed':True,'unchanged':True})
        # A valid Python integer sum outside safe JS range must fail closed.
        self.model('payment',lambda m:m['rules']['Учесть попытку']['set'].update(attempt=['add',9007199254740991,1]))
        self.build();self.assertEqual(self.cli('check',code=2)['status'],'error')
        self.model('payment',lambda m:m['rules']['Учесть попытку']['set'].update(attempt=9007199254740993))
        self.assertNotEqual(self.compile().returncode,0)

    def test_ownership_and_source_drift(self):
        self.build();original=self.js.read_bytes()
        self.assertEqual(original,(HERE/'generated'/'group.mjs').read_bytes())
        self.assertEqual(self.compile(check=True).returncode,0)
        self.js.write_bytes(original+b'\n// drift')
        self.assertNotEqual(self.compile(check=True).returncode,0)
        self.build();self.assertEqual(self.js.read_bytes(),original)
        self.model('order',lambda m:m['rules']['Снять резерв']['set'].update(reserved=False))
        self.assertNotEqual(self.compile().returncode,0);self.assertEqual(self.js.read_bytes(),original)
        shutil.copy2(EXAMPLE/'order.model.json',self.source/'order.model.json')
        self.model('order',lambda m:m['rules']['Снять резерв']['set'].update(mode='SHIPPED'))
        self.assertNotEqual(self.compile().returncode,0)
        shutil.copy2(EXAMPLE/'order.model.json',self.source/'order.model.json')
        self.change(self.source/'order.drakon',lambda d:next(n for n in d['items'].values() if n['type']=='question').update(flag1=0))
        self.assertNotEqual(self.compile().returncode,0);self.assertEqual(self.js.read_bytes(),original)


if __name__=='__main__':unittest.main(verbosity=2)
