// Generated from validated DrakonHub hierarchy. Do not edit.

// Source SHA-256: 972cd4c24511405fa4120ff76e076c65ef419645cc7c87659bf69ddaa9349d66

// Fixed offline runtime for generated synchronous hierarchical machines.
const copy = x => structuredClone(x);
const object=x=>x!==null && typeof x==='object' && !Array.isArray(x) &&
  (Object.getPrototypeOf(x)===Object.prototype || Object.getPrototypeOf(x)===null);
// JSON equality: type-sensitive, object insertion order-independent and
// negative zero equivalent to zero (as parsed by Python's JSON integer model).
function eq(a,b){
    if(a===b)return true;
    if(Array.isArray(a)&&Array.isArray(b))return a.length===b.length&&a.every((x,i)=>eq(x,b[i]));
    if(object(a)&&object(b))return Object.keys(a).length===Object.keys(b).length&&
        Object.keys(a).every(k=>Object.hasOwn(b,k)&&eq(a[k],b[k]));
    return false;
}
function checkJson(x, depth=0, budget={left:100000}) {
    if (--budget.left<0 || depth>32) throw Error('JSON too large');
    if (x===null || typeof x==='boolean' || typeof x==='string' || Number.isSafeInteger(x)) return;
    if (Array.isArray(x) || object(x)) {
        for (const value of Object.values(x)) checkJson(value,depth+1,budget);
        return;
    }
    throw Error('Expected JSON with safe integers');
}
function type(x) {
    if(x===null)return 'null';
    if(typeof x==='boolean')return 'bool';
    if(Number.isSafeInteger(x))return 'int';
    if(typeof x==='string')return 'str';
    if(Array.isArray(x))return 'list';
    if(object(x))return 'object';
    throw Error('Unsupported value type');
}
function read(o,k) {
    if(!Object.hasOwn(o,k))throw Error('Undefined key: '+k);
    return o[k];
}
function bool(x) {
    if(typeof x!=='boolean')throw Error('Guard must be boolean');
    return x;
}
function op(name,...a) {
    const [x,y]=a;
    switch(name){
        case 'add':case 'sub':case 'lt':case 'le':case 'gt':case 'ge':
            if(type(x)!=='int'||type(y)!=='int')throw Error('Expected integer operands');
            if(name==='lt')return x<y;if(name==='le')return x<=y;
            if(name==='gt')return x>y;if(name==='ge')return x>=y;
            {const z=name==='add'?x+y:x-y;if(!Number.isSafeInteger(z))throw Error('Integer overflow');return z;}
        case 'eq':return eq(x,y);
        case 'ne':return !eq(x,y);
        case 'len':
            if(typeof x==='string')return [...x].length;
            if(Array.isArray(x))return x.length;
            if(object(x))return Object.keys(x).length;
            break;
        case 'count':
            if(Array.isArray(x))return x.filter(v=>eq(v,y)).length;
            break;
        case 'at':
            if(Array.isArray(x)&&Number.isSafeInteger(y)&&y>=0){
                if(y<x.length)return x[y];
            }else if(object(x)&&typeof y==='string'){
                if(Object.hasOwn(x,y))return x[y];
            }else break;
            if(a.length===3)return a[2];
            throw Error('Missing item: '+y);
        case 'concat':
            if(a.every(v=>['str','int'].includes(type(v)))){
                const s=a.join('');if([...s].length<=4096)return s;
            }break;
        case 'number':
            if(typeof x==='string'){
                const matches=x.match(/-?[0-9]+/g)||[];
                if(matches.length===1&&Number.isSafeInteger(Number(matches[0])))return Number(matches[0]);
            }break;
    }
    throw Error('Invalid operands: '+name);
}
class Bound extends Error {}
class Violation extends Error {
    constructor(machine,group,property){super(property);Object.assign(this,{machine,group,property});}
}
function frame(machine,inputs,contract,data,mode,path,check){
    checkJson(inputs);
    if(!object(inputs)||!eq(Object.keys(inputs).sort(),Object.keys(contract).sort()))throw Error(machine+': input keys');
    for(const [k,t] of Object.entries(contract))if(type(inputs[k])!==t)throw Error(machine+': invalid input type '+k);
    return {machine,inputs:copy(inputs),data:copy(data),mode,path,results:{},check};
}
function env(f,c) {return {...f.inputs,...f.data,mode:f.mode,results:f.results,events:c.events};}
function patch(f,changes){
    for(const [k,v] of Object.entries(changes)){
        checkJson(v);
        if(type(read(f.data,k))!==type(v))throw Error(f.machine+': changed type '+k);
    }
    Object.assign(f.data,copy(changes));
}
function property(f,c,group,name,value){
    if(!bool(value))throw new Violation(f.machine,group,name);
}
function checkpoint(c){for(const f of c.frames)f.check(f,c,'invariants');}
function record(c,f,kind,extra={}){
    if(c.trace.length>=c.maxSteps)throw new Bound();
    const row={machine:f.machine,path:f.path,mode:f.mode,kind,...extra};c.trace.push(row);return row;
}
function enter(c,f){c.frames.push(f);record(c,f,'enter');checkpoint(c);}
function finish(c,f,row,outcome,outputs){f.check(f,c,'post');const data=outputs();checkJson(data);row.result=outcome;c.frames.pop();return {outcome,data:copy(data)};}
function execute(root,input,maxSteps=1000){
    const result={input,trace:[],events:[]};
    const c={...result,frames:[],maxSteps};
    try{
        checkJson(input);
        if(!Number.isSafeInteger(maxSteps)||maxSteps<1||maxSteps>100000)throw Error('max-steps: 1..100000 required');
        return {...result,status:'ok',...root(c,input)};
    }catch(e){
        const frames=c.frames.map(({machine,path,mode,data,results})=>copy({machine,path,mode,data,results}));
        if(e instanceof Bound)return {...result,status:'incomplete',limit:'max-steps',frames};
        if(e instanceof Violation)return {...result,status:'counterexample',machine:e.machine,group:e.group,property:e.property,frames};
        return {status:'error',message:String(e.message)};
    }
}


function machine_order(c,inputs,path=["order"]) {
  const f=frame("order",inputs,JSON.parse("{\"available\":\"bool\",\"responses\":\"list\"}"),JSON.parse("{}"),"NEW",path,check);
  function check(f,c,group){const e=env(f,c);
    if(group==="invariants") {
      property(f,c,group,"\u041e\u0442\u0433\u0440\u0443\u0437\u043a\u0430 \u0442\u043e\u043b\u044c\u043a\u043e \u043f\u043e\u0441\u043b\u0435 \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u044f \u0440\u0435\u0437\u0435\u0440\u0432\u0430 \u0438 \u043e\u043f\u043b\u0430\u0442\u044b",(bool(op("eq",op("count",read(e,"events"),"ship"),0)) || bool((bool(op("eq",op("count",read(e,"events"),"reserve"),1)) && bool(op("eq",op("count",read(e,"events"),"paid"),1))))));
    }
    if(group==="post") {
      property(f,c,group,"\u0420\u043e\u0432\u043d\u043e \u043e\u0434\u0438\u043d \u0438\u0442\u043e\u0433",op("eq",op("add",op("count",read(e,"events"),"ship"),op("count",read(e,"events"),"reject")),1));
      property(f,c,group,"\u041f\u0440\u0438 \u043e\u0442\u043a\u0430\u0437\u0435 \u043f\u043e\u0441\u043b\u0435 \u0440\u0435\u0437\u0435\u0440\u0432\u0430 \u0432\u044b\u043f\u043e\u043b\u043d\u0435\u043d\u0430 \u043a\u043e\u043c\u043f\u0435\u043d\u0441\u0430\u0446\u0438\u044f",(bool(op("ne",read(e,"mode"),"FAILURE")) || bool(op("eq",op("count",read(e,"events"),"reserve"),op("count",read(e,"events"),"release")))));
    }
  }
  enter(c,f);
  outer: while(true){
    let pc;
    switch(f.mode){
      case "NEW": pc="4"; break;
      case "CHECKING": pc="9"; break;
      case "SHIP": pc="12"; break;
      case "REJECT": pc="15"; break;
      case "SUCCESS": pc="17"; break;
      case "FAILURE": pc="19"; break;
      default: throw Error("Unknown mode: "+f.mode);
    }
    record(c,f,"dispatch");
    while(true){
      const e=env(f,c);
      switch(pc){
        case "3": {
          const row=record(c,f,"action",{node:"3",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: CHECKING"});
          row.target="CHECKING";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "4": {
          const row=record(c,f,"action",{node:"4",text:"\u041f\u0440\u0438\u043d\u044f\u0442\u044c \u0437\u0430\u043a\u0430\u0437"});
          patch(f,{});
          row.event="accepted"; c.events.push(row.event);
          checkpoint(c); pc="3"; continue;
        }
        case "6": {
          const row=record(c,f,"action",{node:"6",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: SHIP"});
          row.target="SHIP";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "7": {
          const row=record(c,f,"action",{node:"7",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: REJECT"});
          row.target="REJECT";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "8": {
          const row=record(c,f,"question",{node:"8",text:"\u041f\u043e\u0434\u0433\u043e\u0442\u043e\u0432\u043a\u0430 \u0443\u0441\u043f\u0435\u0448\u043d\u0430?"});
          const yes=bool(op("eq",op("at",op("at",read(e,"results"),"fulfillment"),"outcome"),"ready"));
          row.answer=yes?"да":"нет";
          pc=yes?"6":"7"; continue;
        }
        case "9": {
          const row=record(c,f,"insertion",{node:"9",text:"fulfillment"});
          const child=machine_fulfillment(c,{["available"]:read(e,"available"),["responses"]:read(e,"responses")},[...path,"fulfillment"]);
          record(c,f,"child_return",{node:"9",child:"fulfillment",outcome:child.outcome});
          Object.defineProperty(f.results,"fulfillment",{value:child,enumerable:true,writable:true,configurable:true});
          checkpoint(c); pc="8"; continue;
        }
        case "11": {
          const row=record(c,f,"action",{node:"11",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: SUCCESS"});
          row.target="SUCCESS";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "12": {
          const row=record(c,f,"action",{node:"12",text:"\u041e\u0444\u043e\u0440\u043c\u0438\u0442\u044c \u0434\u043e\u0441\u0442\u0430\u0432\u043a\u0443"});
          patch(f,{});
          row.event="ship"; c.events.push(row.event);
          checkpoint(c); pc="11"; continue;
        }
        case "14": {
          const row=record(c,f,"action",{node:"14",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: FAILURE"});
          row.target="FAILURE";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "15": {
          const row=record(c,f,"action",{node:"15",text:"\u041e\u0442\u043f\u0440\u0430\u0432\u0438\u0442\u044c \u043e\u0442\u043a\u0430\u0437"});
          patch(f,{});
          row.event="reject"; c.events.push(row.event);
          checkpoint(c); pc="14"; continue;
        }
        case "17": {
          const row=record(c,f,"action",{node:"17",text:"\u0418\u0442\u043e\u0433: shipped"});
          return finish(c,f,row,"shipped",()=>({}));
        }
        case "19": {
          const row=record(c,f,"action",{node:"19",text:"\u0418\u0442\u043e\u0433: rejected"});
          return finish(c,f,row,"rejected",()=>({}));
        }
        default: throw Error("Unknown node: "+pc);
      }
    }
  }
}

function machine_fulfillment(c,inputs,path=["fulfillment"]) {
  const f=frame("fulfillment",inputs,JSON.parse("{\"available\":\"bool\",\"responses\":\"list\"}"),JSON.parse("{}"),"NEW",path,check);
  function check(f,c,group){const e=env(f,c);
    if(group==="invariants") {
      property(f,c,group,"\u0420\u0435\u0437\u0435\u0440\u0432 \u0441\u043d\u0438\u043c\u0430\u0435\u0442\u0441\u044f \u0442\u043e\u043b\u044c\u043a\u043e \u043f\u043e\u0441\u043b\u0435 \u0435\u0433\u043e \u0441\u043e\u0437\u0434\u0430\u043d\u0438\u044f",op("le",op("count",read(e,"events"),"release"),op("count",read(e,"events"),"reserve")));
    }
    if(group==="post") {
      property(f,c,group,"\u0423\u0441\u043f\u0435\u0445 \u0442\u0440\u0435\u0431\u0443\u0435\u0442 \u0440\u0435\u0437\u0435\u0440\u0432\u0430 \u0438 \u043e\u043f\u043b\u0430\u0442\u044b",(bool(op("ne",read(e,"mode"),"SUCCESS")) || bool((bool(op("eq",op("count",read(e,"events"),"reserve"),1)) && bool(op("eq",op("count",read(e,"events"),"paid"),1))))));
    }
  }
  enter(c,f);
  outer: while(true){
    let pc;
    switch(f.mode){
      case "NEW": pc="6"; break;
      case "PAYMENT": pc="11"; break;
      case "CANCEL": pc="14"; break;
      case "SUCCESS": pc="16"; break;
      case "FAILURE": pc="18"; break;
      default: throw Error("Unknown mode: "+f.mode);
    }
    record(c,f,"dispatch");
    while(true){
      const e=env(f,c);
      switch(pc){
        case "3": {
          const row=record(c,f,"action",{node:"3",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: PAYMENT"});
          row.target="PAYMENT";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "4": {
          const row=record(c,f,"action",{node:"4",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: FAILURE"});
          row.target="FAILURE";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "5": {
          const row=record(c,f,"question",{node:"5",text:"\u0422\u043e\u0432\u0430\u0440 \u0437\u0430\u0440\u0435\u0437\u0435\u0440\u0432\u0438\u0440\u043e\u0432\u0430\u043d?"});
          const yes=bool(op("eq",op("at",op("at",read(e,"results"),"stock"),"outcome"),"reserved"));
          row.answer=yes?"да":"нет";
          pc=yes?"3":"4"; continue;
        }
        case "6": {
          const row=record(c,f,"insertion",{node:"6",text:"stock"});
          const child=machine_stock(c,{["available"]:read(e,"available")},[...path,"stock"]);
          record(c,f,"child_return",{node:"6",child:"stock",outcome:child.outcome});
          Object.defineProperty(f.results,"stock",{value:child,enumerable:true,writable:true,configurable:true});
          checkpoint(c); pc="5"; continue;
        }
        case "8": {
          const row=record(c,f,"action",{node:"8",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: SUCCESS"});
          row.target="SUCCESS";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "9": {
          const row=record(c,f,"action",{node:"9",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: CANCEL"});
          row.target="CANCEL";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "10": {
          const row=record(c,f,"question",{node:"10",text:"\u041f\u043b\u0430\u0442\u0451\u0436 \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0451\u043d?"});
          const yes=bool(op("eq",op("at",op("at",read(e,"results"),"payment"),"outcome"),"paid"));
          row.answer=yes?"да":"нет";
          pc=yes?"8":"9"; continue;
        }
        case "11": {
          const row=record(c,f,"insertion",{node:"11",text:"payment"});
          const child=machine_payment(c,{["responses"]:read(e,"responses")},[...path,"payment"]);
          record(c,f,"child_return",{node:"11",child:"payment",outcome:child.outcome});
          Object.defineProperty(f.results,"payment",{value:child,enumerable:true,writable:true,configurable:true});
          checkpoint(c); pc="10"; continue;
        }
        case "13": {
          const row=record(c,f,"action",{node:"13",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: FAILURE"});
          row.target="FAILURE";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "14": {
          const row=record(c,f,"action",{node:"14",text:"\u0421\u043d\u044f\u0442\u044c \u0440\u0435\u0437\u0435\u0440\u0432"});
          patch(f,{});
          row.event="release"; c.events.push(row.event);
          checkpoint(c); pc="13"; continue;
        }
        case "16": {
          const row=record(c,f,"action",{node:"16",text:"\u0418\u0442\u043e\u0433: ready"});
          return finish(c,f,row,"ready",()=>({}));
        }
        case "18": {
          const row=record(c,f,"action",{node:"18",text:"\u0418\u0442\u043e\u0433: rejected"});
          return finish(c,f,row,"rejected",()=>({}));
        }
        default: throw Error("Unknown node: "+pc);
      }
    }
  }
}

function machine_stock(c,inputs,path=["stock"]) {
  const f=frame("stock",inputs,JSON.parse("{\"available\":\"bool\"}"),JSON.parse("{}"),"NEW",path,check);
  function check(f,c,group){const e=env(f,c);
    if(group==="invariants") {
      property(f,c,group,"\u041d\u0435\u0442 \u0440\u0435\u0437\u0435\u0440\u0432\u0430 \u043f\u0440\u0438 \u043e\u0442\u0441\u0443\u0442\u0441\u0442\u0432\u0438\u0438 \u0442\u043e\u0432\u0430\u0440\u0430",(bool(read(e,"available")) || bool(op("eq",op("count",read(e,"events"),"reserve"),0))));
    }
    if(group==="post") {
    }
  }
  enter(c,f);
  outer: while(true){
    let pc;
    switch(f.mode){
      case "NEW": pc="6"; break;
      case "RESERVED": pc="8"; break;
      case "MISSING": pc="10"; break;
      default: throw Error("Unknown mode: "+f.mode);
    }
    record(c,f,"dispatch");
    while(true){
      const e=env(f,c);
      switch(pc){
        case "3": {
          const row=record(c,f,"action",{node:"3",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: RESERVED"});
          row.target="RESERVED";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "4": {
          const row=record(c,f,"action",{node:"4",text:"\u0421\u043e\u0437\u0434\u0430\u0442\u044c \u0440\u0435\u0437\u0435\u0440\u0432"});
          patch(f,{});
          row.event="reserve"; c.events.push(row.event);
          checkpoint(c); pc="3"; continue;
        }
        case "5": {
          const row=record(c,f,"action",{node:"5",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: MISSING"});
          row.target="MISSING";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "6": {
          const row=record(c,f,"question",{node:"6",text:"\u0422\u043e\u0432\u0430\u0440 \u0434\u043e\u0441\u0442\u0443\u043f\u0435\u043d?"});
          const yes=bool(read(e,"available"));
          row.answer=yes?"да":"нет";
          pc=yes?"4":"5"; continue;
        }
        case "8": {
          const row=record(c,f,"action",{node:"8",text:"\u0418\u0442\u043e\u0433: reserved"});
          return finish(c,f,row,"reserved",()=>({}));
        }
        case "10": {
          const row=record(c,f,"action",{node:"10",text:"\u0418\u0442\u043e\u0433: missing"});
          return finish(c,f,row,"missing",()=>({}));
        }
        default: throw Error("Unknown node: "+pc);
      }
    }
  }
}

function machine_payment(c,inputs,path=["payment"]) {
  const f=frame("payment",inputs,JSON.parse("{\"responses\":\"list\"}"),JSON.parse("{\"attempt\":0}"),"NEW",path,check);
  function check(f,c,group){const e=env(f,c);
    if(group==="invariants") {
      property(f,c,group,"\u041d\u0435 \u0431\u043e\u043b\u044c\u0448\u0435 \u0434\u0432\u0443\u0445 \u043f\u043e\u043f\u044b\u0442\u043e\u043a",op("le",read(e,"attempt"),2));
    }
    if(group==="post") {
      property(f,c,group,"\u0412\u043e\u0437\u043c\u043e\u0436\u0435\u043d \u0442\u043e\u043b\u044c\u043a\u043e \u043e\u0434\u0438\u043d \u043f\u043b\u0430\u0442\u0451\u0436",op("le",op("count",read(e,"events"),"paid"),1));
    }
  }
  enter(c,f);
  outer: while(true){
    let pc;
    switch(f.mode){
      case "NEW": pc="3"; break;
      case "TRY": pc="11"; break;
      case "PAID": pc="13"; break;
      case "FAILED": pc="15"; break;
      default: throw Error("Unknown mode: "+f.mode);
    }
    record(c,f,"dispatch");
    while(true){
      const e=env(f,c);
      switch(pc){
        case "3": {
          const row=record(c,f,"action",{node:"3",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: TRY"});
          row.target="TRY";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "5": {
          const row=record(c,f,"action",{node:"5",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: PAID"});
          row.target="PAID";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "6": {
          const row=record(c,f,"action",{node:"6",text:"\u041f\u043e\u0434\u0442\u0432\u0435\u0440\u0434\u0438\u0442\u044c \u043f\u043b\u0430\u0442\u0451\u0436"});
          patch(f,{});
          row.event="paid"; c.events.push(row.event);
          checkpoint(c); pc="5"; continue;
        }
        case "7": {
          const row=record(c,f,"action",{node:"7",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: TRY"});
          row.target="TRY";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "8": {
          const row=record(c,f,"action",{node:"8",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: FAILED"});
          row.target="FAILED";
          f.mode=row.target; checkpoint(c); continue outer;
        }
        case "9": {
          const row=record(c,f,"question",{node:"9",text:"\u041e\u0441\u0442\u0430\u043b\u0438\u0441\u044c \u043f\u043e\u043f\u044b\u0442\u043a\u0438?"});
          const yes=bool(op("lt",read(e,"attempt"),2));
          row.answer=yes?"да":"нет";
          pc=yes?"7":"8"; continue;
        }
        case "10": {
          const row=record(c,f,"question",{node:"10",text:"\u041e\u0442\u0432\u0435\u0442 \u0443\u0441\u043f\u0435\u0448\u0435\u043d?"});
          const yes=bool(op("at",read(e,"responses"),op("sub",read(e,"attempt"),1),false));
          row.answer=yes?"да":"нет";
          pc=yes?"6":"9"; continue;
        }
        case "11": {
          const row=record(c,f,"action",{node:"11",text:"\u0417\u0430\u043f\u0438\u0441\u0430\u0442\u044c \u043f\u043e\u043f\u044b\u0442\u043a\u0443"});
          patch(f,{["attempt"]:op("add",read(e,"attempt"),1)});
          row.event="attempt"; c.events.push(row.event);
          checkpoint(c); pc="10"; continue;
        }
        case "13": {
          const row=record(c,f,"action",{node:"13",text:"\u0418\u0442\u043e\u0433: paid"});
          return finish(c,f,row,"paid",()=>({["attempts"]:read(e,"attempt")}));
        }
        case "15": {
          const row=record(c,f,"action",{node:"15",text:"\u0418\u0442\u043e\u0433: failed"});
          return finish(c,f,row,"failed",()=>({["attempts"]:read(e,"attempt")}));
        }
        default: throw Error("Unknown node: "+pc);
      }
    }
  }
}

export function run(input,maxSteps=1000){return execute(machine_order,input,maxSteps);}

