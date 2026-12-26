"""Independent acceptance and real schedule replay for composed machines."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from control_model import explore
from drakon_compose import Composition
from drakon_format import build_diagram,parse_dsl,save_doc

EXAMPLES=ROOT/'examples'
STOCK=['stock:CHECK','stock:RESERVED']
PAY=['payment:ATTEMPT','payment:PAID']
FINISH=['order:WAIT','order:SHIP','order:SHIPPED']
SUCCESS={'available':True,'responses':[True]}


class ComposeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        for directory in ('composed-order','concurrent-order'):
            shutil.copytree(EXAMPLES/directory,self.folder/directory)
        self.manifest=self.folder/'composed-order.json'
        shutil.copy2(EXAMPLES/'composed-order.json',self.manifest)

    def change(self,path,fun):
        data=json.loads(path.read_text());fun(data);path.write_text(json.dumps(data,ensure_ascii=False))

    def parent_model(self,fun):self.change(self.folder/'composed-order'/'pipeline.model.json',fun)

    def parent_scheme(self,fun):self.scheme('composed-order','pipeline',fun)

    def scheme(self,folder,name,fun):
        p=self.folder/folder/(name+'.dsl');text=fun(p.read_text());p.write_text(text)
        save_doc(build_diagram(parse_dsl(text)),self.folder/folder/(name+'.drakon'))

    def cli(self,cmd,*args,code=0):
        r=subprocess.run([sys.executable,str(ROOT/'scripts'/'drakon_compose.py'),cmd,str(self.manifest),*map(str,args)],capture_output=True,text=True,timeout=40)
        self.assertEqual(r.returncode,code,r.stdout+r.stderr);return json.loads(r.stdout)

    def replay(self,input,schedule,code=0):
        p=self.folder/'evidence.json';p.write_text(json.dumps({'input':input,'schedule':schedule},ensure_ascii=False))
        return self.cli('replay',p,code=code)

    def replay_counter(self,report):
        p=self.folder/'evidence.json';p.write_text(json.dumps(report,ensure_ascii=False))
        result=self.cli('replay',p,code=1)
        self.assertEqual(result,report['counterexample']);return result

    def test_check_and_all_terminal_continuations(self):
        self.assertEqual(self.cli('validate')['status'],'ok')
        report=self.cli('check')
        self.assertEqual((report['status'],report['runs'],report['configs'],report['transitions'],report['continuations'],report['work'],report['outcomes']),
            ('safe',8,169,208,15,352,{'reported_cancelled':10,'reported_shipped':5}))
        c=Composition(self.manifest);count=0
        for available in (False,True):
            for responses in ([],[True],[False,True],[False,False]):
                args={'available':available,'responses':responses};g=c.group
                options=explore(g.initial(args),lambda s:g.successors(s,args),g.terminal,
                                lambda s:g.property_failure(s,args) is None,collect_terminal_traces=True)
                self.assertEqual(options['status'],'safe')
                self.assertEqual(len(options['outcomes']),len(options['terminal_traces']))
                for terminal,schedule in zip(options['outcomes'],options['terminal_traces']):
                    actual=self.replay(args,schedule);count+=1
                    success=available and any(responses);attempts=1 if responses and responses[0] else 2
                    self.assertEqual(actual['child']['state'],terminal)
                    self.assertEqual(actual['outcome'],'reported_shipped' if success else 'reported_cancelled')
                    self.assertEqual(actual['data']['attempts'],attempts)
                    result=actual['parent']['results']['fulfillment']
                    self.assertEqual(result['data']['attempts'],attempts)
                    self.assertEqual(result['data']['reserved'],available)
                    self.assertEqual(result['data']['refunded'],bool(not available and any(responses)))
                    self.assertEqual(actual['events'][0],'accepted')
                    self.assertEqual(actual['events'][1:-1],terminal['events'])
                    self.assertEqual(actual['events'][-1],'notify-shipped' if success else 'notify-cancelled')
        self.assertEqual(count,15)

    def test_two_orders_waiting_state_and_output_contract(self):
        a=self.replay(SUCCESS,STOCK+PAY+FINISH);b=self.replay(SUCCESS,PAY+STOCK+FINISH)
        self.assertEqual(a['events'],['accepted','reserve','attempt','paid','ship','notify-shipped'])
        self.assertEqual(b['events'],['accepted','attempt','paid','reserve','ship','notify-shipped'])
        for r in (a,b):
            self.assertEqual(r['child']['parent_waiting'],{'mode':'PROCESS','data':{'attempts':0},'results':{},'events':['accepted']})
            insert=next(x for x in r['trace'] if x['kind']=='insertion')
            child_return=next(x for x in r['trace'] if x['kind']=='child_return')
            self.assertEqual((insert['mode'],child_return['mode']),('PROCESS','PROCESS'))
            self.assertEqual(r['parent']['results']['fulfillment']['outcome'],'shipped')

    def test_parent_mutation_only_later_schedule_fails(self):
        # Incorrect assumption: successful group must have reserved before payment.
        # A single chosen order would miss the bug.
        self.parent_model(lambda m:m['rules']['Отгрузка состоялась?'].update(test=['and',
           ['eq',['at',['at','$results','fulfillment'],'outcome'],'shipped'],
           ['eq',['at','$events',1],'reserve']]))
        self.assertEqual(self.replay(SUCCESS,STOCK+PAY+FINISH)['status'],'ok')
        self.assertEqual(self.replay(SUCCESS,PAY+STOCK+FINISH,code=1)['status'],'violation')
        report=self.cli('check',code=1);r=self.replay_counter(report)
        self.assertEqual(r['violation']['property'],'Итог соответствует реальному результату группы')
        self.assertEqual(r['events'][1],'attempt');self.assertIn('notify-cancelled',r['events'])

    def test_parent_invariant_during_child_step(self):
        self.parent_model(lambda m:m['invariants'].update({'Неверное допущение об очереди':['or',
            ['eq',['count','$events','paid'],0],['eq',['count','$events','reserve'],1]]}))
        report=self.cli('check',code=1);r=self.replay_counter(report)
        self.assertEqual(r['violation']['group'],'parent-invariants')
        self.assertEqual(r['violation']['property'],'Неверное допущение об очереди')
        self.assertEqual(r['parent']['mode'],'PROCESS')
        self.assertEqual(r['parent']['results'],{})
        self.assertFalse(any(row['kind']=='child_return' for row in r['trace']))
        self.assertIn('paid',r['events']);self.assertNotIn('reserve',r['events'])

    def test_child_native_mutation_stops_parent(self):
        self.scheme('concurrent-order','order',lambda s:s.replace('Переход: WAIT','Переход: SHIP'))
        report=self.cli('check',code=1);r=self.replay_counter(report)
        self.assertEqual(r['schedule'],['order:WAIT','order:SHIP'])
        self.assertEqual(r['events'],['accepted','ship'])
        self.assertEqual(r['parent']['results'],{})
        self.assertEqual(r['violation']['group'],'group-invariants')

    def test_deadlock_cycle_incomplete_do_not_resume(self):
        group_model=self.folder/'concurrent-order'/'order.model.json'
        self.change(group_model,lambda m:m['rules']['Оба результата получены?'].update(test=False))
        dead=self.replay_counter(self.cli('check',code=1))
        self.assertEqual(dead['status'],'deadlock')
        self.assertEqual(dead['parent']['results'],{})
        shutil.copy2(EXAMPLES/'concurrent-order'/'order.model.json',group_model)
        self.change(self.folder/'concurrent-order'/'group.json',lambda m:m.update(waitModes={}))
        cycle=self.replay_counter(self.cli('check',code=1))
        self.assertEqual(cycle['status'],'cycle')
        self.assertEqual(cycle['parent']['results'],{})
        self.assertEqual(cycle['schedule'],['order:WAIT'])
        shutil.copy2(EXAMPLES/'concurrent-order'/'group.json',self.folder/'concurrent-order'/'group.json')
        # Shared work budget is global across all alternatives and inputs.
        partial=self.cli('check','--max-work',10,code=3)
        self.assertEqual(partial['status'],'incomplete')
        self.assertEqual(partial['continuations'],0)
        self.assertEqual(partial['prefix']['parent']['results'],{})
        self.assertEqual(self.cli('check','--max-work',351,code=3)['status'],'incomplete')
        self.assertEqual(self.cli('check','--max-work',352)['status'],'safe')
        self.assertEqual(self.cli('check','--max-runs',1,code=3)['limit'],'max-runs')
        self.assertEqual(self.replay(SUCCESS,['stock:CHECK'],code=3)['status'],'incomplete')

    def test_types_contract_and_path(self):
        self.assertEqual(self.replay({'available':1,'responses':[]},[],code=2)['status'],'error')
        self.parent_model(lambda m:m['calls']['fulfillment']['args'].update(available=1))
        self.assertEqual(self.cli('check',code=2)['status'],'error')
        shutil.copy2(EXAMPLES/'composed-order'/'pipeline.model.json',self.folder/'composed-order'/'pipeline.model.json')
        self.change(self.manifest,lambda m:m['outputs']['attempts'].update(type='bool'))
        self.assertIn('output type mismatch',self.cli('check',code=2)['message'])
        shutil.copy2(EXAMPLES/'composed-order.json',self.manifest)
        self.change(self.manifest,lambda m:m.update(groupPath='../outside.json'))
        self.assertIn('escapes',self.cli('validate',code=2)['message'])

    def test_native_drift_and_repeated_activation(self):
        path=self.folder/'composed-order'/'pipeline.drakon';d=json.loads(path.read_text())
        q=next(n for n in d['items'].values() if n['type']=='question');q['flag1']=1-q['flag1'];path.write_text(json.dumps(d))
        self.assertEqual(self.cli('validate',code=2)['status'],'error')
        shutil.copy2(EXAMPLES/'composed-order'/'pipeline.drakon',path)
        # Keep both terminal outcomes reachable but allow a structural cycle
        # back to the one insertion. Even an always-false guard must not hide
        # the unsupported contract of repeated activation.
        self.parent_scheme(lambda s:s.replace('      Переход: SUCCESS','      ? Повторить обработку?\n        да:\n          Переход: PROCESS\n        нет:\n          Переход: SUCCESS'))
        self.parent_model(lambda m:m['rules'].update({'Повторить обработку?':{'test':False}}))
        self.assertIn('Repeated group activation',self.cli('validate',code=2)['message'])

    def test_default_control_model_report_unchanged(self):
        c=Composition(self.manifest);g=c.group
        args=SUCCESS;start=g.initial(args)
        call=lambda collect:explore(start,lambda s:g.successors(s,args),g.terminal,lambda s:g.property_failure(s,args) is None,collect_terminal_traces=collect)
        old=call(False);new=call(True)
        self.assertNotIn('terminal_traces',old)
        traces=new.pop('terminal_traces')
        self.assertEqual(old,new)
        self.assertEqual(len(traces),len(new['outcomes']))


if __name__=='__main__':unittest.main()
