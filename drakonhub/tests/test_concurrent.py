"""Independent concurrent model acceptance and replay through its CLI."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from control_model import explore, replay
from drakon_concurrent import ConcurrentGroup
from drakon_format import build_diagram, parse_dsl, save_doc

EXAMPLE=ROOT/'examples'/'concurrent-order'


class ConcurrentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)/'example'
        shutil.copytree(EXAMPLE,self.folder)
        self.manifest=self.folder/'group.json'

    def json_change(self,path,change):
        data=json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data,ensure_ascii=False))

    def model(self,name,change):
        self.json_change(self.folder/(name+'.model.json'),change)

    def scheme(self,name,change):
        p=self.folder/(name+'.dsl')
        text=change(p.read_text());p.write_text(text)
        save_doc(build_diagram(parse_dsl(text)),self.folder/(name+'.drakon'))

    def cli(self,command,*args,code=0):
        r=subprocess.run([sys.executable,str(ROOT/'scripts'/'drakon_concurrent.py'),command,str(self.manifest),*map(str,args)],capture_output=True,text=True)
        self.assertEqual(r.returncode,code,r.stdout+r.stderr)
        return json.loads(r.stdout)

    def test_cli_and_independent_all_terminal_configs(self):
        self.assertEqual(self.cli('validate')['status'],'ok')
        report=self.cli('check')
        self.assertEqual((report['runs'],report['configs'],report['transitions'],report['outcomes']),
                         (8,169,208,{'shipped':5,'cancelled':10}))
        h=ConcurrentGroup(self.manifest)
        for available in (False,True):
            for responses in ([],[True],[False,True],[False,False]):
                args=dict(available=available,responses=responses)
                outcome=explore(h.initial(args),lambda s:h.successors(s,args),h.terminal,lambda s:h.property_failure(s,args) is None)
                self.assertEqual(outcome['status'],'safe')
                paid=any(responses[:2]); success=available and paid
                attempts=1 if responses and responses[0] else 2
                for end in outcome['outcomes']:
                    with self.subTest(args=args,events=end['events']):
                        self.assertEqual(end['results']['order']['outcome'],'shipped' if success else 'cancelled')
                        self.assertEqual(end['events'].count('attempt'),attempts)
                        self.assertEqual(end['events'].count('reserve'),int(available))
                        self.assertEqual(end['events'].count('paid'),int(paid))
                        self.assertEqual(end['events'].count('ship'),int(success))
                        self.assertEqual(end['events'].count('release'),int(available and not success))
                        self.assertEqual(end['events'].count('refund'),int(paid and not success))
                        if success:
                            self.assertGreater(end['events'].index('ship'),end['events'].index('reserve'))
                            self.assertGreater(end['events'].index('ship'),end['events'].index('paid'))

    def test_both_completion_orders_and_atomicity(self):
        h=ConcurrentGroup(self.manifest); args={'available':True,'responses':[True]}
        initial=h.initial(args)
        self.assertEqual({n for n,_ in h.successors(initial,args)},{'stock:CHECK','payment:ATTEMPT'})
        stock=['stock:CHECK','stock:RESERVED']; payment=['payment:ATTEMPT','payment:PAID']
        finish=['order:WAIT','order:SHIP','order:SHIPPED']
        first=h.replay(args,stock+payment+finish)
        second=h.replay(args,payment+stock+finish)
        self.assertEqual(first['state']['events'],['reserve','attempt','paid','ship'])
        self.assertEqual(second['state']['events'],['attempt','paid','reserve','ship'])
        self.assertEqual(first['steps'][0]['after']['control']['stock'],'RESERVED')
        self.assertEqual(first['steps'][0]['after']['shared']['reserved'],True)
        self.assertEqual(first['steps'][0]['after']['control']['payment'],'ATTEMPT')
        self.assertEqual(first['steps'][0]['after']['results'],{})
        for r in (first,second):
            self.assertEqual(r['state']['results']['order']['outcome'],'shipped')
            self.assertIsNone(r['violation'])
            self.assertEqual(r['steps'][-3]['mode'],'WAIT')
        with self.assertRaisesRegex(ValueError,'Disabled'):
            h.replay(args,['order:WAIT'])

    def test_actual_graph_race_mutation_cli_replay(self):
        # A valid changed native edge lets WAIT proceed before its child results.
        self.scheme('order',lambda s:s.replace('Переход: WAIT','Переход: SHIP'))
        bad=self.cli('check',code=1)
        self.assertEqual(bad['status'],'violation')
        counter=bad['counterexample']
        self.assertEqual(counter['trace'],['order:WAIT','order:SHIP'])
        self.assertEqual(counter['state']['events'],['ship'])
        self.assertEqual(counter['violation']['property'],'Доставка только после двух успешных результатов')
        evidence=self.folder/'evidence.json';evidence.write_text(json.dumps(bad,ensure_ascii=False))
        repeated=self.cli('replay',evidence)
        self.assertEqual({k:v for k,v in repeated.items() if k!='status'},counter)
        self.assertEqual(counter['steps'][0]['nodes'][0]['answer'],'нет')

    def test_compensation_mutation(self):
        self.model('order',lambda m:m['rules']['Вернуть деньги'].update({'set':{'refunded':False}}))
        bad=self.cli('check',code=1)
        self.assertEqual(bad['status'],'violation')
        self.assertIn('refund',bad['counterexample']['state']['events'])
        self.assertFalse(bad['counterexample']['state']['shared']['refunded'])

    def test_shared_ownership_and_control_data(self):
        self.model('order',lambda m:m['rules']['Снять резерв']['set'].update(reserved=False))
        self.assertEqual(self.cli('validate',code=2)['status'],'error')
        shutil.copy2(EXAMPLE/'order.model.json',self.folder/'order.model.json')
        self.model('order',lambda m:m['rules']['Снять резерв']['set'].update(mode='SHIPPED'))
        self.assertEqual(self.cli('validate',code=2)['status'],'error')
        shutil.copy2(EXAMPLE/'order.model.json',self.folder/'order.model.json')
        self.json_change(self.manifest,lambda m:m['shared'].update(reserved={'owner':'order','slot':'reserved'}))
        self.assertEqual(self.cli('validate',code=2)['status'],'error')

    def test_no_implicit_event_channel(self):
        self.model('order',lambda m:m['rules']['Оба результата получены?'].update(test=['gt',['len','$events'],0]))
        self.assertIn('event history',self.cli('validate',code=2)['message'])

    def test_nested_call_rejected(self):
        self.scheme('order',lambda s:s.replace('Оформить доставку','+ stock'))
        def change(m):
            m['rules'].pop('Оформить доставку')
            m['calls']={'stock':{'machine':'stock','args':{'available':True}}}
        self.model('order',change)
        self.assertIn('nested calls',self.cli('validate',code=2)['message'])

    def test_action_failure_not_partially_committed(self):
        self.model('payment',lambda m:m['rules']['Платёж подтверждён?'].update(test=1))
        h=ConcurrentGroup(self.manifest);args={'available':True,'responses':[True]}
        state=h.initial(args);before=copy.deepcopy(state)
        with self.assertRaises(ValueError):
            h.transition(state,args,'payment')
        self.assertEqual(state,before)

    def test_limits_deadlock_and_cycle_are_distinct(self):
        self.assertEqual(self.cli('check','--max-configs',1,code=3)['status'],'incomplete')
        self.assertEqual(self.cli('check','--max-runs',1,code=3)['status'],'incomplete')
        self.model('order',lambda m:m['rules']['Оба результата получены?'].update(test=False))
        dead=self.cli('check',code=1)
        self.assertEqual(dead['status'],'deadlock')
        self.assertEqual(set(dead['counterexample']['state']['results']),{'stock','payment'})
        shutil.copy2(EXAMPLE/'order.model.json',self.folder/'order.model.json')
        self.json_change(self.manifest,lambda m:m.update(waitModes={}))
        cycle=self.cli('check',code=1)
        self.assertEqual(cycle['status'],'cycle')
        h=ConcurrentGroup(self.manifest)
        evidence=cycle['counterexample']
        repeated=h.replay(evidence['input'],evidence['trace'][:cycle['report']['cycle_start']])
        self.assertEqual(repeated['state'],evidence['state'])

    def test_full_configuration_identity(self):
        # Same control mode but different pending computational values must not
        # be collapsed; the second successor reveals the violation.
        start={'mode':'active','data':0}
        def successors(s):
            if s['data']<2:
                yield 'inc',{'mode':'active','data':s['data']+1}
        r=explore(start,successors,lambda s:False,lambda s:s['data']<2)
        self.assertEqual(r['status'],'violation')
        self.assertEqual(replay(start,successors,r['trace']),r['state'])

    def test_optional_reachability_witnesses_strict_coverage(self):
        h=ConcurrentGroup(self.manifest)
        default=self.cli('check')
        self.assertNotIn('witnesses',default)
        report=self.cli('check','--coverage')
        self.assertTrue(report['coverage_complete'])
        self.assertEqual(report['unreachable'],{name:[] for name in h.machines})
        self.assertEqual(sum(len(modes) for modes in report['witnesses'].values()),11)
        evidence=self.folder/'coverage-witness.json'
        for name,machine in h.machines.items():
            self.assertEqual(set(report['witnesses'][name]),machine.states)
            for mode,witness in report['witnesses'][name].items():
                evidence.write_text(json.dumps(witness))
                reached=self.cli('replay',evidence)
                self.assertEqual(reached['state']['control'][name],mode)
        self.assertEqual(self.cli('check','--require-coverage'),report)
        self.json_change(self.manifest,lambda m:m['domains'].update(available=[False]))
        restricted=self.cli('check','--coverage')
        self.assertEqual(restricted['status'],'safe')
        self.assertTrue(restricted['coverage_complete'])
        self.assertEqual(restricted['unreachable'],{'order':['SHIP','SHIPPED'],'stock':['RESERVED'],'payment':[]})
        strict=self.cli('check','--require-coverage',code=1)
        self.assertEqual(strict,{**restricted,'status':'unreachable'})

    def test_incomplete_or_failure_only_unobserved(self):
        for flag in ('--max-configs','--max-runs'):
            partial=self.cli('check','--require-coverage',flag,1,code=3)
            self.assertFalse(partial['coverage_complete'])
            self.assertNotIn('unreachable',partial)
            self.assertTrue(any(partial['unobserved'].values()))
        self.scheme('order',lambda s:s.replace('Переход: WAIT','Переход: SHIP'))
        failure=self.cli('check','--require-coverage',code=1)
        self.assertEqual(failure['status'],'violation')
        self.assertFalse(failure['coverage_complete'])
        self.assertNotIn('unreachable',failure)
        # The failing state is still reachable: witness ends in violation.
        witness=failure['witnesses']['order']['SHIPPED']
        reached=ConcurrentGroup(self.manifest).replay(witness['input'],witness['trace'])
        self.assertIsNotNone(reached['violation'])
        for mutation in ('deadlock','cycle'):
            for ext in ('dsl','drakon','model.json'):
                shutil.copy2(EXAMPLE/('order.'+ext),self.folder/('order.'+ext))
            shutil.copy2(EXAMPLE/'group.json',self.manifest)
            if mutation=='deadlock':
                self.model('order',lambda m:m['rules']['Оба результата получены?'].update(test=False))
            else:self.json_change(self.manifest,lambda m:m.update(waitModes={}))
            incomplete=self.cli('check','--require-coverage',code=1)
            self.assertEqual(incomplete['status'],mutation)
            self.assertFalse(incomplete['coverage_complete'])
            self.assertNotIn('unreachable',incomplete)

    def test_observer_detached_shortest_and_terminal_traces(self):
        observed={}
        def states(s):
            for n in {0:[1,2],1:[3],2:[4],4:[3]}.get(s['n'],[]):
                yield str(n),{'n':n,'nested':{'value':n}}
        def observer(state,trace):
            observed[state['n']]=list(trace)
            state['n']=-1;state['nested']['value']=-1;trace.append('bad')
        result=explore({'n':0,'nested':{'value':0}},states,lambda s:s['n']==3,
                       lambda s:s['n']==s['nested']['value'],observe=observer,collect_terminal_traces=True)
        self.assertEqual(result['status'],'safe')
        self.assertEqual(observed,{0:[],1:['1'],2:['2'],3:['1','3'],4:['2','4']})
        self.assertEqual(result['outcomes'],[{'n':3,'nested':{'value':3}}])
        self.assertEqual(result['terminal_traces'],[['1','3']])

    def test_native_drift_rejected(self):
        p=self.folder/'order.drakon';doc=json.loads(p.read_text())
        q=next(n for n in doc['items'].values() if n['type']=='question');q['flag1']=1-q['flag1']
        p.write_text(json.dumps(doc))
        self.assertEqual(self.cli('validate',code=2)['status'],'error')


if __name__=='__main__':unittest.main()
