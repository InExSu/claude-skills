#!/usr/bin/env python3
"""Composition acceptance: actual Node CLI vs Python model and all terminal witnesses."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
HUB=HERE.parents[2]/'drakonhub';EXAMPLES=HUB/'examples'
COMPILER=HERE.parents[1]/'scripts'/'compile_compose_js.py'
sys.path.insert(0,str(HUB/'scripts'))
from control_model import explore
from drakon_compose import Composition
from drakon_format import build_diagram,parse_dsl,save_doc

STOCK=['stock:CHECK','stock:RESERVED']
PAY=['payment:ATTEMPT','payment:PAID']
FINISH=['order:WAIT','order:SHIP','order:SHIPPED']
SUCCESS={'available':True,'responses':[True]}


class Verify(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.source=self.folder/'source';self.source.mkdir()
        for directory in ('composed-order','concurrent-order'):
            shutil.copytree(EXAMPLES/directory,self.source/directory)
        self.manifest=self.source/'composed-order.json';shutil.copy2(EXAMPLES/'composed-order.json',self.manifest)
        self.generated=self.folder/'generated';shutil.copy2(HERE/'cli.mjs',self.folder/'cli.mjs')

    def compile(self,check=False):
        return subprocess.run([sys.executable,str(COMPILER),str(self.manifest),str(self.generated)]+(['--check'] if check else []),
                              capture_output=True,text=True,timeout=40)

    def build(self):
        p=self.compile();self.assertEqual(p.returncode,0,p.stderr)

    def change(self,path,fn):
        obj=json.loads(path.read_text());fn(obj);path.write_text(json.dumps(obj,ensure_ascii=False))

    def parent_model(self,fn):self.change(self.source/'composed-order'/'pipeline.model.json',fn)

    def scheme(self,folder,name,fn):
        p=self.source/folder/(name+'.dsl');text=fn(p.read_text());p.write_text(text)
        save_doc(build_diagram(parse_dsl(text)),self.source/folder/(name+'.drakon'))

    def cli(self,cmd,*options,data=None,raw=None,code=0):
        if raw is None and data is not None:raw=json.dumps(data,ensure_ascii=False)
        p=subprocess.run(['node',str(self.folder/'cli.mjs'),cmd,*map(str,options)],input=raw,capture_output=True,text=True,timeout=40)
        self.assertEqual(p.returncode,code,p.stdout+p.stderr)
        return json.loads(p.stdout)

    def replay(self,args,schedule,code=0,work=10000):
        actual=self.cli('replay','--max-work',work,data={'input':args,'schedule':schedule},code=code)
        self.assertEqual(actual,Composition(self.manifest).replay(args,schedule,work))
        return actual

    def report(self,code=0,options=(),kwargs=None):
        expected=Composition(self.manifest).check(**(kwargs or {}))
        actual=self.cli('check',*options,code=code)
        self.assertEqual(actual,expected)
        if 'counterexample' in actual:
            self.assertEqual(self.cli('replay',data=actual,code=code),actual['counterexample'])
        return actual

    def test_full_check_and_every_terminal_witness(self):
        self.build()
        self.assertEqual(self.cli('validate'),{'status':'ok','parent':'pipeline','group':'concurrent_fulfillment',
                'states':['CANCEL','NEW','PROCESS','REPORT_CANCEL','REPORT_SUCCESS','SUCCESS'],
                'workers':['order','stock','payment'],'outputs':{'attempts':'int','reserved':'bool','refunded':'bool'}})
        result=self.report()
        self.assertEqual((result['runs'],result['work'],result['configs'],result['transitions'],result['continuations'],result['outcomes']),
                         (8,352,169,208,15,{'reported_cancelled':10,'reported_shipped':5}))
        c=Composition(self.manifest);g=c.group;count=parent_steps=child_steps=0
        for available in (False,True):
            for responses in ([],[True],[False,True],[False,False]):
                args={'available':available,'responses':responses}
                child_report=explore(g.initial(args),lambda s:g.successors(s,args),g.terminal,
                    lambda s:g.property_failure(s,args) is None,collect_terminal_traces=True)
                for terminal,schedule in zip(child_report['outcomes'],child_report['terminal_traces']):
                    actual=self.replay(args,schedule);count+=1
                    parent_steps+=len(actual['trace']);child_steps+=len(actual['child']['steps'])
                    success=available and any(responses);attempts=1 if responses and responses[0] else 2
                    # Requirements separately asserted, not only differential parity.
                    self.assertEqual(actual['outcome'],'reported_shipped' if success else 'reported_cancelled')
                    self.assertEqual(actual['data']['attempts'],attempts)
                    self.assertEqual(actual['child']['state'],terminal)
                    self.assertEqual(actual['events'],['accepted',*terminal['events'],'notify-shipped' if success else 'notify-cancelled'])
                    exported=actual['parent']['results']['fulfillment']['data']
                    self.assertEqual(exported,{'attempts':attempts,'reserved':available,'refunded':bool(not available and any(responses))})
                    self.assertEqual(actual['child']['parent_waiting'],{'mode':'PROCESS','data':{'attempts':0},'results':{},'events':['accepted']})
                    self.assertEqual(next(t for t in actual['trace'] if t['kind']=='insertion')['mode'],'PROCESS')
                    self.assertEqual(next(t for t in actual['trace'] if t['kind']=='child_return')['mode'],'PROCESS')
        self.assertEqual(count,15)
        print(f'{count}/15 terminal continuations: {parent_steps} exact parent trace rows, {child_steps} exact child before/after steps')

    def test_both_orders_and_parent_mutation(self):
        self.build()
        a=self.replay(SUCCESS,STOCK+PAY+FINISH);b=self.replay(SUCCESS,PAY+STOCK+FINISH)
        self.assertEqual(a['events'],['accepted','reserve','attempt','paid','ship','notify-shipped'])
        self.assertEqual(b['events'],['accepted','attempt','paid','reserve','ship','notify-shipped'])
        self.parent_model(lambda m:m['rules']['Отгрузка состоялась?'].update(test=['and',
            ['eq',['at',['at','$results','fulfillment'],'outcome'],'shipped'],
            ['eq',['at','$events',1],'reserve']]))
        self.assertNotEqual(self.compile(check=True).returncode,0)
        self.build()
        self.assertEqual(self.replay(SUCCESS,STOCK+PAY+FINISH)['status'],'ok')
        self.assertEqual(self.replay(SUCCESS,PAY+STOCK+FINISH,code=1)['status'],'violation')
        r=self.report(code=1)['counterexample']
        self.assertEqual(r['violation']['property'],'Итог соответствует реальному результату группы')
        self.assertEqual(r['events'][1],'attempt')
        self.assertIn('notify-cancelled',r['events'])

    def test_parent_invariant_checked_during_child(self):
        self.parent_model(lambda m:m['invariants'].update({'Неверное допущение об очереди':['or',
            ['eq',['count','$events','paid'],0],['eq',['count','$events','reserve'],1]]}))
        self.build();bad=self.report(code=1)['counterexample']
        self.assertEqual(bad['violation']['group'],'parent-invariants')
        self.assertEqual(bad['violation']['property'],'Неверное допущение об очереди')
        self.assertEqual(bad['parent']['mode'],'PROCESS')
        self.assertEqual(bad['parent']['results'],{})
        self.assertFalse(any(row['kind']=='child_return' for row in bad['trace']))

    def test_child_native_race_and_compensation_mutation(self):
        self.scheme('concurrent-order','order',lambda s:s.replace('Переход: WAIT','Переход: SHIP'))
        self.build();r=self.report(code=1)['counterexample']
        self.assertEqual(r['schedule'],['order:WAIT','order:SHIP'])
        self.assertEqual(r['events'],['accepted','ship'])
        self.assertEqual(r['parent']['results'],{})
        self.assertEqual(r['violation']['group'],'group-invariants')
        for ext in ('dsl','drakon'):
            shutil.copy2(EXAMPLES/'concurrent-order'/('order.'+ext),self.source/'concurrent-order'/('order.'+ext))
        self.change(self.source/'concurrent-order'/'order.model.json',lambda m:m['rules']['Вернуть деньги'].update({'set':{'refunded':False}}))
        self.build();r=self.report(code=1)['counterexample']
        self.assertIn('refund',r['events']);self.assertEqual(r['parent']['results'],{})

    def test_limits_deadlock_cycle_and_partial(self):
        self.build()
        for flag,val,kwargs,code in [
            ('--max-work',10,{'max_work':10},3),('--max-work',351,{'max_work':351},3),
            ('--max-work',352,{'max_work':352},0),('--max-runs',1,{'max_runs':1},3)]:
            self.report(code=code,options=(flag,val),kwargs=kwargs)
        p=self.report(code=3,options=('--max-work',10),kwargs={'max_work':10})['prefix']
        self.assertEqual(p['parent']['results'],{})
        self.assertEqual(self.replay(SUCCESS,['stock:CHECK'],code=3)['status'],'incomplete')
        self.assertEqual(self.replay(SUCCESS,STOCK+PAY+FINISH,code=3,work=1)['status'],'incomplete')
        model=self.source/'concurrent-order'/'order.model.json'
        self.change(model,lambda m:m['rules']['Оба результата получены?'].update(test=False))
        self.build();dead=self.report(code=1)['counterexample']
        self.assertEqual(dead['status'],'deadlock');self.assertEqual(dead['parent']['results'],{})
        shutil.copy2(EXAMPLES/'concurrent-order'/'order.model.json',model)
        self.change(self.source/'concurrent-order'/'group.json',lambda m:m.update(waitModes={}))
        self.build();cycle=self.report(code=1)['counterexample']
        self.assertEqual(cycle['status'],'cycle');self.assertEqual(cycle['parent']['results'],{})
        self.assertEqual(cycle['schedule'],['order:WAIT'])

    def test_typed_exports_read_only_and_input(self):
        self.build()
        self.assertEqual(self.cli('replay',data={'input':{'available':1,'responses':[]},'schedule':[]},code=2)['status'],'error')
        self.change(self.manifest,lambda m:m['outputs']['attempts'].update(type='bool'))
        self.build();self.assertIn('output type mismatch',self.cli('check',code=2)['message'])
        shutil.copy2(EXAMPLES/'composed-order.json',self.manifest)
        self.parent_model(lambda m:m['calls']['fulfillment']['args'].update(available=1))
        self.build();self.assertEqual(self.cli('check',code=2)['status'],'error')
        shutil.copy2(EXAMPLES/'composed-order'/'pipeline.model.json',self.source/'composed-order'/'pipeline.model.json')
        self.parent_model(lambda m:m['rules']['Зафиксировать число попыток']['set'].update(results=[]))
        self.assertNotEqual(self.compile().returncode,0)
        shutil.copy2(EXAMPLES/'composed-order'/'pipeline.model.json',self.source/'composed-order'/'pipeline.model.json')
        self.change(self.source/'concurrent-order'/'group.json',lambda m:m['shared'].update(reserved={'owner':'order','slot':'reserved'}))
        self.assertNotEqual(self.compile().returncode,0)

    def test_lexical_numeric_and_unsupported(self):
        self.build()
        for raw in [
            '{"input":{"available":true,"responses":[1.0]},"schedule":[]}',
            '{"input":{"available":true,"responses":[1e0]},"schedule":[]}',
            '{"input":{"available":true,"responses":[9007199254740993]},"schedule":[]}',
            '{"input":{"available":false,"available":true,"responses":[]},"schedule":[]}',
        ]:
            self.assertEqual(self.cli('replay',raw=raw,code=2)['status'],'error')
        text=json.dumps({'input':{'available':False,'responses':[True,'text 1.0','escaped " 2e3',r'\ 4.0']},'schedule':[]})
        self.assertEqual(self.cli('replay',raw=text,code=3)['status'],'incomplete')
        self.parent_model(lambda m:m['rules']['Зафиксировать число попыток']['set'].update(attempts=['add',9007199254740991,1]))
        self.build();self.assertEqual(self.cli('check',code=2)['status'],'error')
        self.parent_model(lambda m:m['rules']['Зафиксировать число попыток']['set'].update(attempts=9007199254740993))
        self.assertNotEqual(self.compile().returncode,0)

    def test_provenance_and_drift_both_modules(self):
        self.build()
        original={name:(self.generated/name).read_bytes() for name in ('child.mjs','composition.mjs')}
        for name,data in original.items():self.assertEqual(data,(HERE/'generated'/name).read_bytes())
        # The actual child module is precisely the already-tested #18 output
        # plus its fixed helper export boundary, not a new child implementation.
        base=(HERE.parent/'concurrent-js'/'generated'/'group.mjs').read_bytes()
        self.assertTrue(original['child.mjs'].startswith(base))
        self.assertIn(b'export {groupFailure,groupTerminal,groupSuccessors',original['child.mjs'][len(base):])
        self.assertEqual(self.compile(check=True).returncode,0)
        for name in original:
            p=self.generated/name;p.write_bytes(original[name]+b'\n// drift')
            self.assertNotEqual(self.compile(check=True).returncode,0)
            self.build();self.assertEqual(p.read_bytes(),original[name])
        # Native-only polarity drift (DSL unchanged) must not overwrite either artifact.
        p=self.source/'composed-order'/'pipeline.drakon';doc=json.loads(p.read_text())
        q=next(n for n in doc['items'].values() if n['type']=='question');q['flag1']=1-q['flag1']
        p.write_text(json.dumps(doc))
        self.assertNotEqual(self.compile().returncode,0)
        for name,data in original.items():self.assertEqual((self.generated/name).read_bytes(),data)


if __name__=='__main__':unittest.main(verbosity=2)
