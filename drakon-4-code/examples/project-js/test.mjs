import {test} from 'node:test';
import o_Assert from 'node:assert/strict';
import {v_Profile_Validate,o_Run_Create,v_RWD,v_Error_Set} from '../../scripts/project-profile.mjs';

const o_Fields={
  i_Count:{s_Owner:'stock',m_Type:'int'},
  s_Result:{s_Owner:'order',m_Type:['ready','missing']},
  b_Paid:{s_Owner:'order',m_Type:'bool'}
};
function o_Step_Create(c_Action){
  return {s_Owner:'order',a_Read:['i_Count'],a_Write:['s_Result'],c_Action};
}
function v_Order_Process(ns){ ns.s_Result=ns.i_Count>0?'ready':'missing'; }
const o_Step=o_Step_Create(v_Order_Process);

test('validate owners, unions and optional Hungarian names',()=>{
  v_Profile_Validate(o_Fields,[o_Step],true);
  o_Assert.throws(()=>v_Profile_Validate(o_Fields,[{...o_Step,a_Write:['i_Count']}]),/owner/);
  o_Assert.throws(()=>v_Profile_Validate(o_Fields,[{...o_Step,a_Read:['unknown']}]),/unknown/);
  const o_Bad={b_Count:o_Fields.i_Count};
  v_Profile_Validate(o_Bad,[]);
  o_Assert.throws(()=>v_Profile_Validate(o_Bad,[],true),/prefix/);
  o_Assert.throws(()=>v_Profile_Validate({s_X:{s_Owner:'x',m_Type:[]}},[]),/type/);
});
test('read across owners, commit only declared output',()=>{
  const ns={i_Count:2,s_Result:'missing'},rwd=o_Run_Create();
  v_RWD(rwd,ns,o_Fields,o_Step);
  o_Assert.equal(ns.s_Result,'ready');
  o_Assert.equal(rwd.o_Error,false);
  o_Assert.ok(rwd.a_Profile[0].f_Ms>=0);
});
test('contract errors roll back and stop subsequent effects',()=>{
  for(const c_Action of [
    ns=>{ns.s_Result='ready';ns.i_Count=0;},
    ns=>{ns.s_Result='ready';void ns.b_Paid;},
    ns=>{ns.s_Result='other';},
    ns=>{ns.s_Result='ready';return true;},
    (ns,rwd)=>{ns.s_Result='ready';v_Error_Set(rwd,'declined');}
  ]){
    const ns={i_Count:1,s_Result:'missing'},rwd=o_Run_Create();
    v_RWD(rwd,ns,o_Fields,o_Step_Create(c_Action));
    v_RWD(rwd,ns,o_Fields,o_Step);
    o_Assert.ok(rwd.o_Error);
    o_Assert.equal(rwd.a_Profile.length,1);
    o_Assert.deepEqual(ns,{i_Count:1,s_Result:'missing'});
  }
});
test('invalid input cannot reach an action',()=>{
  const rwd=o_Run_Create();
  v_RWD(rwd,{i_Count:true},o_Fields,o_Step);
  o_Assert.match(rwd.o_Error.s_Message,/i_Count/);
});
