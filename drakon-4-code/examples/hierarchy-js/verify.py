#!/usr/bin/env python3
"""Independent acceptance, exact interpreter parity, mutations and drift."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
HUB=HERE.parents[2]/'drakonhub'
COMPILER=HERE.parents[1]/'scripts'/'compile_hierarchy_js.py'
EXAMPLE=HUB/'examples'/'hierarchy'
sys.path.insert(0,str(HUB/'scripts'))
from drakon_hierarchy import Hierarchy
from drakon_format import build_diagram,parse_dsl,save_doc

EXPECTED=[
    ([], ['accepted','reserve','attempt','attempt','release','reject']),
    ([True], ['accepted','reserve','attempt','paid','ship']),
    ([False], ['accepted','reserve','attempt','attempt','release','reject']),
    ([False,True], ['accepted','reserve','attempt','attempt','paid','ship']),
    ([False,False], ['accepted','reserve','attempt','attempt','release','reject']),
]


class Verify(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.source=self.folder/'source'
        shutil.copytree(EXAMPLE,self.source)
        self.manifest=self.source/'hierarchy.json'
        self.output=self.folder/'generated'/'machines.mjs'
        shutil.copy(HERE/'cli.mjs',self.folder/'cli.mjs')

    def r_map_Get(self, *a_args):
        return subprocess.run(
            [sys.executable, str(COMPILER.with_name('hierarchy_map.py')),
             str(self.manifest), *a_args], capture_output=True, text=True)

    def test_map_contract(self):
        r_map = self.r_map_Get('--max-depth', '3')
        self.assertEqual(r_map.returncode, 0, r_map.stderr)
        self.assertIn('order → fulfillment → payment', r_map.stdout)
        self.assertIn('payment: NEW → TRY', r_map.stdout)
        self.assertNotIn('order: NEW → CHECKING', r_map.stdout)
        self.assertEqual(self.r_map_Get('--max-depth', '2').returncode, 1)
        self.assertEqual(self.r_map_Get('--max-depth', '0').returncode, 2)
        r_focus = self.r_map_Get('--focus', 'fulfillment')
        self.assertIn('CANCEL', r_focus.stdout)
        self.assertNotIn('NEW → TRY', r_focus.stdout)
        self.assertEqual(self.r_map_Get('--focus', 'unknown').returncode, 2)

    def test_map_shared_child(self):
        self.scheme('order', lambda s_text: s_text.replace(
            '+ fulfillment', '+ early\n      + fulfillment'))
        self.model('order', lambda o_model: o_model['calls'].update(
            early={'machine': 'payment', 'args': {'responses': '$responses'}}))
        r_map = self.r_map_Get('--max-depth', '2')
        self.assertEqual(r_map.returncode, 1, r_map.stderr)
        self.assertIn('order → fulfillment → payment', r_map.stdout)
        self.assertIn('early → payment', r_map.stdout)
        self.assertEqual(r_map.stdout.count('payment: NEW → TRY'), 1)

    def test_map_rejects_drift(self):
        (self.source/'payment.dsl').write_text('# drift')
        r_map = self.r_map_Get()
        self.assertEqual(r_map.returncode, 2)
        self.assertFalse(r_map.stdout)

    def r_Audit_Process(self, *a_args):
        return subprocess.run(
            [sys.executable, str(COMPILER.with_name('hierarchy_audit.py')),
             str(self.manifest), *a_args], capture_output=True, text=True)

    def test_transition_inputs(self):
        self.generate()
        sys.path.insert(0, str(COMPILER.parent))
        from hierarchy_audit import a_Coverage_Get
        r_report = self.r_Audit_Process()
        self.assertEqual(r_report.returncode, 0, r_report.stderr)
        o_report = json.loads(r_report.stdout)
        self.assertEqual(o_report['a_Review'], [['transit', 'payment', 'NEW']])
        self.assertEqual(o_report['i_Runs'], 10)
        self.assertEqual(o_report['i_Total'], 57)
        self.assertEqual(o_report['a_Missing'], [])
        a_seen = set()
        for o_test in o_report['a_Tests']:
            r_run = self.run_js(o_test['o_Input'])
            self.assertEqual(r_run['status'], 'ok')
            a_hits = a_Coverage_Get(r_run['trace'])
            self.assertEqual(set(map(tuple, o_test['a_New'])), a_hits - a_seen)
            a_seen.update(a_hits)
        self.assertEqual(len(a_seen), 57)
        self.assertIn('m_order --> m_fulfillment', self.r_map_Get('--mermaid').stdout)

    def test_audit_bounds_and_missing(self):
        for s_limit in ('--max-runs', '--max-steps'):
            r_report = self.r_Audit_Process(s_limit, '1')
            self.assertEqual(r_report.returncode, 3)
            self.assertEqual(json.loads(r_report.stdout)['s_Status'], 'incomplete')
        o_manifest = json.loads(self.manifest.read_text())
        o_manifest['domains']['available'] = [False]
        self.manifest.write_text(json.dumps(o_manifest))
        r_report = self.r_Audit_Process()
        self.assertEqual(r_report.returncode, 1)
        self.assertIn(['payment', 'mode', 'TRY'], json.loads(r_report.stdout)['a_Missing'])

    def test_audit_equivalent_arms(self):
        self.scheme('stock', lambda s_text: s_text.replace(
            'Переход: MISSING', 'Создать резерв\n          Переход: RESERVED').replace(
            '    = MISSING\n      Итог: missing', ''))
        self.model('stock', lambda o_model: o_model.update(invariants={'always': True}))
        r_report = self.r_Audit_Process()
        self.assertEqual(r_report.returncode, 1, r_report.stderr)
        self.assertTrue(any(a_item[:2] == ['same-arms','stock']
                            for a_item in json.loads(r_report.stdout)['a_Review']))

    def test_mismatched_child_input(self):
        self.model('order', lambda o_model: o_model['calls']['fulfillment']['args'].update(available='$responses'))
        self.assertIn('expected bool', self.build().stderr)

    def build(self,check=False):
        return subprocess.run([sys.executable,str(COMPILER),str(self.manifest),str(self.output)]+(['--check'] if check else []),capture_output=True,text=True)

    def generate(self):
        result=self.build()
        self.assertEqual(result.returncode,0,result.stderr)

    def run_js(self,args,steps=1000):
        a=subprocess.run(['node',str(self.folder/'cli.mjs'),str(steps)],input=json.dumps(args),capture_output=True,text=True)
        result=json.loads(a.stdout)
        self.assertEqual(a.returncode,{'ok':0,'counterexample':1,'incomplete':3,'error':2}[result['status']])
        return result

    def scheme(self,name,change):
        p=self.source/(name+'.dsl');text=change(p.read_text())
        p.write_text(text)
        save_doc(build_diagram(parse_dsl(text)),self.source/(name+'.drakon'))

    def model(self,name,change):
        p=self.source/(name+'.model.json');m=json.loads(p.read_text());change(m);p.write_text(json.dumps(m,ensure_ascii=False))

    def test_acceptance_exact_trace(self):
        self.generate(); h=Hierarchy(self.manifest)
        covered=set(); rows=0
        for available in (False,True):
            for responses,expected in EXPECTED:
                args={'available':available,'responses':responses}
                actual=self.run_js(args)
                self.assertEqual(actual,h.run(args))
                self.assertEqual(actual['status'],'ok')
                want=expected if available else ['accepted','reject']
                self.assertEqual(actual['events'],want)
                self.assertEqual(actual['outcome'],'shipped' if want[-1]=='ship' else 'rejected')
                trace=actual['trace'];rows+=len(trace)
                for i,row in enumerate(trace):
                    if row['kind']=='dispatch': covered.add((row['machine'],row['mode']))
                    if row['kind']=='insertion':
                        self.assertEqual(trace[i+1]['kind'],'enter')
                        resumed=next(r for r in trace[i+1:] if r['path']==row['path'])
                        self.assertEqual((resumed['kind'],resumed['mode']),('child_return',row['mode']))
        self.assertEqual(len(covered),18)
        print(f'10 independent CLI cases, {rows} full trace rows, 18/18 states')

    def test_bounds(self):
        self.generate();h=Hierarchy(self.manifest);args={'available':True,'responses':[False,True]}
        for budget in (1,7,12,25,40):
            self.assertEqual(self.run_js(args,budget),h.run(args,max_steps=budget))
        self.assertEqual(self.run_js(args,1)['status'],'incomplete')
        self.assertEqual(self.run_js(args,0)['status'],'error')

    def test_actual_scheme_mutation(self):
        self.generate()
        args={'available':False,'responses':[]}
        self.assertEqual(self.run_js(args)['events'],['accepted','reject'])
        self.scheme('order',lambda s:s.replace('Переход: SHIP','Переход: TEMP').replace('Переход: REJECT','Переход: SHIP').replace('Переход: TEMP','Переход: REJECT'))
        self.assertNotEqual(self.build(True).returncode,0)
        self.generate()
        result=self.run_js(args)
        self.assertEqual(result,Hierarchy(self.manifest).run(args))
        self.assertEqual(result['status'],'counterexample')
        self.assertEqual(result['events'],['accepted','ship'])

    def test_child_mutation(self):
        self.model('stock',lambda m:m['rules']['Товар доступен?'].update(test=True))
        self.generate();args={'available':False,'responses':[]}
        actual=self.run_js(args)
        self.assertEqual(actual,Hierarchy(self.manifest).run(args))
        self.assertEqual((actual['status'],actual['machine']),('counterexample','stock'))

    def test_post_property_failure(self):
        self.model('payment', lambda m:m['post'].update({'false post':False}))
        self.generate();args={'available':True,'responses':[True]}
        self.assertEqual(self.run_js(args),Hierarchy(self.manifest).run(args))

    def test_repeated_child_instances(self):
        self.manifest.write_text(json.dumps({'version':1,'root':'order','machines':['order','payment'],'domains':{'responses':[[False,False]]}}))
        self.scheme('order',lambda _: '# Два вызова\n  $ Управляющее состояние\n    = NEW\n      + first\n      Переход: SECOND\n    = SECOND\n      + second\n      Переход: DONE\n    = DONE\n      Итог: done\n')
        def change(m):
            m.clear();m.update(initialMode='NEW',inputs={'responses':'list'},calls={k:{'machine':'payment','args':{'responses':'$responses'}} for k in ('first','second')},outputs={k:['at',['at',['at','$results',k],'data'],'attempts'] for k in ('first','second')},post={'two pairs':['eq',['count','$events','attempt'],4]})
        self.model('order',change);self.generate()
        args={'responses':[False,False]}
        actual=self.run_js(args)
        self.assertEqual(actual,Hierarchy(self.manifest).run(args))
        self.assertEqual(actual['data'],{'first':2,'second':2})
        self.assertEqual(actual['events'],['attempt']*4)

    def test_bad_input_and_model(self):
        self.generate()
        for args in ({'available':1,'responses':[]},{'available':True}, {'available':True,'responses':[], 'extra':0}):
            self.assertEqual(self.run_js(args)['status'],'error')
        self.model('payment',lambda m:m['rules']['Записать попытку']['set'].update(mode='PAID'))
        self.assertNotEqual(self.build().returncode,0)

    def expression_fixture(self,outputs):
        self.manifest.write_text(json.dumps({'version':1,'root':'order','machines':['order'],'domains':{'n':[0]}}))
        self.scheme('order',lambda _: '# Вычисления\n  $ Управляющее состояние\n    = NEW\n      Переход: DONE\n    = DONE\n      Итог: done\n')
        def change(m):
            m.clear();m.update(initialMode='NEW',inputs={'n':'int'},outputs=outputs,post={'terminal':True})
        self.model('order',change)

    def test_expression_parity(self):
        self.expression_fixture({
            'unicode':['len','🐉'],
            'ascii_number':['number','номер -17'],
            'objects':['eq',['lit',{'a':1,'b':False}],['lit',{'b':False,'a':1}]],
            'types':['ne',False,0],
            'nested':['ne',['lit',[False]],['lit',[0]]],
            'zero':['eq','$n',0],
            'add':['add',9007199254740990,1],
            'sub':['sub',-9007199254740990,1],
        })
        self.generate()
        result=self.run_js({'n':-0})
        self.assertEqual(result,Hierarchy(self.manifest).run({'n':0}))
        self.assertEqual(result['data'],{'unicode':1,'ascii_number':-17,'objects':True,'types':True,'nested':True,
                                        'zero':True,'add':9007199254740991,'sub':-9007199254740991})
        # JSON.parse("-0") produces JS negative zero; Python reads int 0.
        raw=subprocess.run(['node',str(self.folder/'cli.mjs')],input='{"n":-0}',capture_output=True,text=True)
        self.assertEqual(json.loads(raw.stdout),result)

    def test_unsafe_integer_fail_closed(self):
        for number in (9007199254740992,9007199254740993,-9007199254740992):
            self.expression_fixture({'bad':number})
            self.assertNotEqual(self.build().returncode,0)
        self.expression_fixture({'ok':'$n'})
        manifest=json.loads(self.manifest.read_text())
        manifest['domains']['n']=[9007199254740993]
        self.manifest.write_text(json.dumps(manifest))
        self.assertNotEqual(self.build().returncode,0)
        self.expression_fixture({'ok':'$n'})
        self.generate()
        for number in (9007199254740992,9007199254740993):
            self.assertEqual(self.run_js({'n':number})['status'],'error')
        for expression in (['add',9007199254740991,1],['sub',-9007199254740991,1]):
            self.expression_fixture({'overflow':expression})
            self.generate()
            self.assertEqual(self.run_js({'n':0})['status'],'error')

    def test_cli_integer_literal_spelling(self):
        self.generate()
        for token in ('1.0','1e0','-0.0','0E+2'):
            # Values nested in a list are rejected before the machine runs,
            # even though the chosen path never reads the list.
            raw='{"available":false,"responses":[{"x":'+token+'}]}'
            result=subprocess.run(['node',str(self.folder/'cli.mjs')],input=raw,capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            self.assertIn('integer literals',json.loads(result.stdout)['message'])
        raw=json.dumps({'available':False,'responses':['1.0','1e0','quoted " -0.0',r'backslash \ 2E+3']})
        ok=subprocess.run(['node',str(self.folder/'cli.mjs')],input=raw,capture_output=True,text=True)
        self.assertEqual(ok.returncode,0)
        self.assertEqual(json.loads(ok.stdout)['events'],['accepted','reject'])

    def test_number_ascii_contract(self):
        self.expression_fixture({'number':['number','номер ١٧']})
        self.generate()
        self.assertEqual(self.run_js({'n':0})['status'],'error')
        with self.assertRaises(ValueError):
            Hierarchy(self.manifest).run({'n':0})

    def test_native_drift_and_generated_drift(self):
        self.generate()
        expected=self.output.read_bytes()
        self.assertEqual(expected,(HERE/'generated'/'machines.mjs').read_bytes())
        self.assertEqual(self.build(True).returncode,0)
        self.output.write_bytes(expected+b'\n// manual edit\n')
        self.assertNotEqual(self.build(True).returncode,0)
        self.generate();self.assertEqual(self.output.read_bytes(),expected)
        p=self.source/'stock.drakon';doc=json.loads(p.read_text())
        q=next(n for n in doc['items'].values() if n['type']=='question');q['flag1']=1-q['flag1']
        p.write_text(json.dumps(doc))
        self.assertNotEqual(self.build().returncode,0)
        self.assertEqual(self.output.read_bytes(),expected)

if __name__=='__main__':unittest.main(verbosity=2)
