// Optional synchronous boundary for trusted DRAKON actions. No transition table.
const o_Types=new Map([
  ['bool',['b_',m_Value=>typeof m_Value==='boolean']],
  ['int',['i_',Number.isSafeInteger]],
  ['float',['f_',Number.isFinite]],
  ['str',['s_',m_Value=>typeof m_Value==='string']]
]);

function a_Type_Get(m_Type){
  if(o_Types.has(m_Type))return o_Types.get(m_Type);
  if(Array.isArray(m_Type)&&m_Type.length&&m_Type.every(s_Key=>typeof s_Key==='string'&&s_Key.length))
    return ['s_',m_Value=>m_Type.includes(m_Value)];
  throw TypeError('Invalid field type');
}

export function v_Profile_Validate(o_Fields,a_Steps,b_Hungarian=false){
  for(const [s_Key,{s_Owner,m_Type}] of Object.entries(o_Fields)){
    if(typeof s_Owner!=='string'||!s_Owner.trim())throw TypeError('Missing owner: '+s_Key);
    const [s_Prefix]=a_Type_Get(m_Type);
    if(b_Hungarian&&!s_Key.startsWith(s_Prefix))throw TypeError('Wrong prefix: '+s_Key);
  }
  for(const {s_Owner,a_Read,a_Write,c_Action} of a_Steps){
    if(typeof s_Owner!=='string'||!s_Owner.trim()||!Array.isArray(a_Read)||!Array.isArray(a_Write)
        ||typeof c_Action!=='function'||c_Action.constructor.name!=='Function')
      throw TypeError('Expected synchronous action with explicit read/write sets');
    for(const s_Key of [...a_Read,...a_Write]){
      if(typeof s_Key!=='string'||!Object.hasOwn(o_Fields,s_Key))throw TypeError('unknown field: '+s_Key);
      if(a_Write.includes(s_Key)&&o_Fields[s_Key].s_Owner!==s_Owner)throw TypeError('Wrong owner: '+s_Key);
    }
  }
}

export function o_Run_Create(){
  return {o_Error:false,a_Profile:[]};
}

export function v_Error_Set(rwd,s_Message){
  if(!rwd.o_Error)rwd.o_Error={s_Message:String(s_Message)};
}

function v_Value_Check(o_Fields,s_Key,m_Value){
  const [,c_Check]=a_Type_Get(o_Fields[s_Key].m_Type);
  if(!c_Check(m_Value))throw TypeError('Invalid value: '+s_Key);
}

export function v_RWD(rwd,ns,o_Fields,o_Step){
  if(rwd.o_Error)return;
  const f_Start=performance.now();
  const {s_Owner,a_Read,a_Write,c_Action}=o_Step;
  try{
    v_Profile_Validate(o_Fields,[o_Step]);
    const o_Patch=new Map();
    for(const s_Key of a_Read){
      if(!Object.hasOwn(ns,s_Key))throw TypeError('Missing input: '+s_Key);
      v_Value_Check(o_Fields,s_Key,ns[s_Key]);
    }
    const o_View=new Proxy({},{
      get(o_Target,s_Key){
        if(!a_Read.includes(s_Key))throw TypeError('Undeclared read: '+String(s_Key));
        return o_Patch.has(s_Key)?o_Patch.get(s_Key):ns[s_Key];
      },
      set(o_Target,s_Key,m_Value){
        if(!a_Write.includes(s_Key))throw TypeError('Undeclared write: '+String(s_Key));
        v_Value_Check(o_Fields,s_Key,m_Value);
        o_Patch.set(s_Key,m_Value);
        return true;
      },
      deleteProperty(){throw TypeError('Deletion forbidden');},
      defineProperty(){throw TypeError('Definition forbidden');}
    });
    if(c_Action(o_View,rwd)!==undefined)throw TypeError('Action must return void');
    if(!rwd.o_Error){
      for(const s_Key of o_Patch.keys()){
        if(!Object.getOwnPropertyDescriptor(ns,s_Key)?.writable)throw TypeError('Missing writable output: '+s_Key);
      }
      for(const [s_Key,m_Value] of o_Patch)ns[s_Key]=m_Value;
    }
  }catch(o_Error){
    v_Error_Set(rwd,o_Error?.message??String(o_Error));
  }finally{
    rwd.a_Profile.push({s_Owner,s_Action:c_Action.name,f_Ms:performance.now()-f_Start,b_Ok:!rwd.o_Error});
  }
}
