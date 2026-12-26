// Generated from validated concurrent native DRAKON group. Do not edit.

// Graph/model/runtime SHA-256: fdd97814a08c6f12dd5d4b2758c179b9f8ece1c2dcd2c93ac7e16bce5368436a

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


// Fixed finite-group scheduler. Embedded after hierarchy-runtime.mjs helpers.
function requireGroup(ok,msg){if(!ok)throw Error(msg);}
function canonical(x){
    if(Array.isArray(x))return '['+x.map(canonical).join(',')+']';
    if(b_ObjectGroup(x))return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
    return JSON.stringify(x);
}
function b_ObjectGroup(x){return x!==null && typeof x==='object' && !Array.isArray(x);}
function own(obj,k,v){Object.defineProperty(obj,k,{value:v,writable:true,enumerable:true,configurable:true});}
function refreshShared(state){
    state.shared=Object.fromEntries(Object.entries(spec.shared).map(([alias,{owner,slot}])=>[alias,copy(state.data[owner][slot])]));
}
export function initial(args){
    checkJson(args);
    requireGroup(b_ObjectGroup(args)&&eq(Object.keys(args).sort(),Object.keys(spec.domains).sort()),'Input keys must match domains');
    const state={control:{},data:{},results:{},events:[]};
    for(const [name,m] of Object.entries(spec.machines)){own(state.control,name,m.start);own(state.data,name,copy(m.initial));}
    refreshShared(state);
    for(const [actor,m] of Object.entries(spec.machines))for(const [arg,b] of Object.entries(spec.bindings[actor])){
        if(Object.hasOwn(b,'input'))requireGroup(type(read(args,b.input))===m.inputs[arg],actor+'/'+arg+': invalid input type');
    }
    return state;
}
function groupEnv(state,args,name,snapshot=state.shared){
    const inputs=Object.fromEntries(Object.entries(spec.bindings[name]).map(([arg,b])=>[
        arg,Object.hasOwn(b,'input')?read(args,b.input):read(snapshot,b.shared)
    ]));
    const results=Object.fromEntries((Object.hasOwn(spec.resultReads,name)?spec.resultReads[name]:[]).filter(n=>Object.hasOwn(state.results,n)).map(n=>[n,state.results[n]]));
    return {...inputs,...state.data[name],mode:state.control[name],results,events:state.events};
}
function groupTerminal(state){return Object.keys(state.results).length===Object.keys(spec.machines).length;}
function groupFailure(state,args){
    for(const actor of Object.keys(spec.machines)){
        const e=groupEnv(state,args,actor);
        const p=machineChecks[actor](e,'invariants');
        if(p)return p;
        if(Object.hasOwn(state.results,actor)){
            const post=machineChecks[actor](e,'post');
            if(post)return post;
        }
    }
    const e={...state,input:args};
    return checkGroup(e,'group-invariants')||(groupTerminal(state)?checkGroup(e,'group-post'):null);
}
export function advance(state,args,name){
    requireGroup(Object.hasOwn(spec.machines,name),'Unknown machine: '+name);
    if(Object.hasOwn(state.results,name))return null;
    const target=copy(state), mode=state.control[name], records=[];
    // Handler mutates only private scratch. Errors throw before any commit.
    machineHandlers[name](target,args,state.shared,records,mode);
    refreshShared(target);
    if((Object.hasOwn(spec.waitModes,name)?spec.waitModes[name]:[]).includes(mode)&&canonical(target)===canonical(state))return null;
    return {target,records};
}
function* groupSuccessors(state,args){
    for(const name of Object.keys(spec.machines)){
        const step=advance(state,args,name);
        if(step)yield [name+':'+state.control[name],step.target];
    }
}
export function replay(args,trace){
    requireGroup(Array.isArray(trace),'Trace must be array');
    let state=initial(args);const steps=[];
    for(const label of trace){
        requireGroup(!groupFailure(state,args),'Cannot continue replay after a violation');
        requireGroup(typeof label==='string'&&label.includes(':'),'Invalid transition ID');
        const [name,mode]=[label.slice(0,label.indexOf(':')),label.slice(label.indexOf(':')+1)];
        requireGroup(Object.hasOwn(spec.machines,name)&&state.control[name]===mode,'Disabled transition: '+label);
        const step=advance(state,args,name);
        requireGroup(step!==null,'Disabled transition: '+label);
        steps.push({actor:name,mode,nodes:step.records,before:state,after:step.target});
        state=step.target;
    }
    return {input:args,trace,steps,state,violation:groupFailure(state,args)};
}
function cycleTrace(edges,paths){
    const color=new Map();
    for(const start of edges.keys()){
        if(color.has(start))continue;
        color.set(start,1);
        const stack=[[start,edges.get(start)[Symbol.iterator]()]],ancestry=new Map([[start,0]]),labels=[];
        while(stack.length){
            const [node,children]=stack.at(-1);
            const nxt=children.next();
            if(nxt.done){
                color.set(node,2);ancestry.delete(node);stack.pop();if(labels.length)labels.pop();continue;
            }
            const [label,target]=nxt.value;
            if(color.get(target)===1){
                const prefix=paths.get(target);
                return [prefix.concat(labels.slice(ancestry.get(target)),label),prefix.length,target];
            }
            if(!color.has(target)){
                color.set(target,1);ancestry.set(target,stack.length);labels.push(label);
                stack.push([target,(edges.get(target)||[])[Symbol.iterator]()]);
            }
        }
    }
    return null;
}
function groupExplore(args,limit,observe=null){
    const start=initial(args),fingerprint=canonical(start);
    const states=new Map([[fingerprint,start]]),paths=new Map([[fingerprint,[]]]),edges=new Map();
    const queue=[fingerprint],outcomes=[];let cursor=0,truncated=false,edgeCount=0;
    while(cursor<queue.length){
        const id=queue[cursor++],state=states.get(id),trace=paths.get(id);
        edges.set(id,[]);
        if(observe)observe(copy(state),[...trace]);
        if(groupFailure(state,args))return {status:'violation',trace,state,visited:states.size,transitions:edgeCount};
        if(groupTerminal(state)){outcomes.push(state);continue;}
        const options=[...groupSuccessors(state,args)];
        if(!options.length)return {status:'deadlock',trace,state,visited:states.size,transitions:edgeCount};
        for(const [label,target] of options){
            const dest=canonical(target);
            if(!states.has(dest)){
                if(states.size>=limit){truncated=true;continue;}
                states.set(dest,target);paths.set(dest,[...trace,label]);queue.push(dest);
            }
            edges.get(id).push([label,dest]);edgeCount++;
        }
    }
    const lasso=cycleTrace(edges,paths);
    if(lasso){
        const [trace,cycle_start,id]=lasso;
        return {status:'cycle',trace,cycle_start,state:states.get(id),visited:states.size,transitions:edgeCount,incomplete:truncated};
    }
    return {status:truncated?'incomplete':'safe',visited:states.size,transitions:edgeCount,outcomes};
}
// Lazy domain enumeration: no materialization of the Cartesian product.
function* words(symbols,length,prefix=[]){
    if(length===0){yield prefix;return;}
    for(const value of symbols)yield* words(symbols,length-1,[...prefix,value]);
}
function* domain(d){
    if(Array.isArray(d)){yield* d;return;}
    for(let n=0;n<=d.maxLength;n++)yield* words(d.alphabet,n);
}
function* inputs(keys=Object.keys(spec.domains),i=0,row={}){
    if(i===keys.length){yield row;return;}
    const k=keys[i];
    for(const x of domain(spec.domains[k]))yield* inputs(keys,i+1,{...row,[k]:x});
}
export function check(maxRuns=1000,maxConfigs=10000,{coverage=false,requireCoverage=false}={}){
    requireGroup(Number.isSafeInteger(maxRuns)&&maxRuns>=1,'max-runs must be positive');
    requireGroup(Number.isSafeInteger(maxConfigs)&&maxConfigs>=1,'max-configs must be positive');
    let runs=0,configs=0,transitions=0;const outcomes={},examples={};
    const collect=coverage||requireCoverage;
    const witnesses=collect?Object.fromEntries(Object.keys(spec.machines).map(n=>[n,{}])):null;
    function coverageFields(complete){
        if(!collect)return {};
        const unobserved=Object.fromEntries(Object.entries(spec.machines).map(([name,m])=>
            [name,m.states.filter(mode=>!Object.hasOwn(witnesses[name],mode))]));
        const fields={coverage_complete:complete,witnesses,unobserved};
        if(complete)fields.unreachable=copy(unobserved);
        return fields;
    }
    for(const args of inputs()){
        if(runs>=maxRuns)return {status:'incomplete',limit:'max-runs',runs,configs,transitions,outcomes,...coverageFields(false)};
        runs++;
        const observe=collect?(state,trace)=>{
            for(const [name,mode] of Object.entries(state.control))
                if(!Object.hasOwn(witnesses[name],mode))own(witnesses[name],mode,{input:copy(args),trace:[...trace]});
        }:null;
        const report=groupExplore(args,maxConfigs,observe);
        configs+=report.visited;transitions+=report.transitions;
        if(report.status!=='safe'){
            const result={status:report.status,runs,configs,transitions,input:args,report,...coverageFields(false)};
            if(Object.hasOwn(report,'trace'))result.counterexample=replay(args,report.trace);
            return result;
        }
        for(const end of report.outcomes){
            const outcome=end.results[spec.root].outcome;
            own(outcomes,outcome,(Object.hasOwn(outcomes,outcome)?outcomes[outcome]:0)+1);
            if(!Object.hasOwn(examples,outcome))own(examples,outcome,end);
        }
    }
    const reach=coverageFields(true);
    const status=requireCoverage&&Object.values(reach.unreachable).some(modes=>modes.length)?'unreachable':'safe';
    return {status,runs,configs,transitions,outcomes,examples,...reach};
}
export function validate(){return {status:'ok',coordinator:spec.root,machines:Object.fromEntries(
    Object.entries(spec.machines).map(([name,m])=>[name,m.states]))};}


const spec=JSON.parse("{\"root\":\"order\",\"domains\":{\"available\":[false,true],\"responses\":[[],[true],[false,true],[false,false]]},\"bindings\":{\"order\":{\"reserved\":{\"shared\":\"reserved\"},\"charged\":{\"shared\":\"charged\"}},\"stock\":{\"available\":{\"input\":\"available\"}},\"payment\":{\"responses\":{\"input\":\"responses\"}}},\"shared\":{\"reserved\":{\"owner\":\"stock\",\"slot\":\"reserved\"},\"charged\":{\"owner\":\"payment\",\"slot\":\"charged\"},\"released\":{\"owner\":\"order\",\"slot\":\"released\"},\"refunded\":{\"owner\":\"order\",\"slot\":\"refunded\"}},\"resultReads\":{\"order\":[\"stock\",\"payment\"]},\"waitModes\":{\"order\":[\"WAIT\"]},\"machines\":{\"order\":{\"start\":\"WAIT\",\"states\":[\"CANCELLED\",\"COMPENSATE\",\"SHIP\",\"SHIPPED\",\"WAIT\"],\"initial\":{\"released\":false,\"refunded\":false},\"inputs\":{\"reserved\":\"bool\",\"charged\":\"bool\"}},\"stock\":{\"start\":\"CHECK\",\"states\":[\"CHECK\",\"REJECTED\",\"RESERVED\"],\"initial\":{\"reserved\":false},\"inputs\":{\"available\":\"bool\"}},\"payment\":{\"start\":\"ATTEMPT\",\"states\":[\"ATTEMPT\",\"FAILED\",\"PAID\"],\"initial\":{\"attempt\":0,\"charged\":false},\"inputs\":{\"responses\":\"list\"}}}}");

function handler_order(target,args,snapshot,records,mode){
  let pc;
  switch(mode){
    case "WAIT": pc="7"; break;
    case "SHIP": pc="10"; break;
    case "COMPENSATE": pc="18"; break;
    case "SHIPPED": pc="20"; break;
    case "CANCELLED": pc="22"; break;
    default: throw Error("Unknown mode: "+mode);
  }
  while(true){
    const e=groupEnv(target,args,"order",snapshot);
    switch(pc){
      case "3": {
        const row={node:"3",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: SHIP"}; records.push(row);
        row.target="SHIP"; target.control["order"]=row.target; return;
      }
      case "4": {
        const row={node:"4",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: COMPENSATE"}; records.push(row);
        row.target="COMPENSATE"; target.control["order"]=row.target; return;
      }
      case "5": {
        const row={node:"5",type:"question",text:"\u041f\u043e\u0434\u0433\u043e\u0442\u043e\u0432\u043a\u0430 \u0443\u0441\u043f\u0435\u0448\u043d\u0430?"}; records.push(row);
        const yes=bool((bool(op("eq",op("at",op("at",read(e,"results"),"stock"),"outcome"),"reserved")) && bool(op("eq",op("at",op("at",read(e,"results"),"payment"),"outcome"),"paid"))));
        row.answer=yes?"да":"нет";
        pc=yes?"3":"4"; continue;
      }
      case "6": {
        const row={node:"6",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: WAIT"}; records.push(row);
        row.target="WAIT"; target.control["order"]=row.target; return;
      }
      case "7": {
        const row={node:"7",type:"question",text:"\u041e\u0431\u0430 \u0440\u0435\u0437\u0443\u043b\u044c\u0442\u0430\u0442\u0430 \u043f\u043e\u043b\u0443\u0447\u0435\u043d\u044b?"}; records.push(row);
        const yes=bool((bool(op("ne",op("at",read(e,"results"),"stock",null),null)) && bool(op("ne",op("at",read(e,"results"),"payment",null),null))));
        row.answer=yes?"да":"нет";
        pc=yes?"5":"6"; continue;
      }
      case "9": {
        const row={node:"9",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: SHIPPED"}; records.push(row);
        row.target="SHIPPED"; target.control["order"]=row.target; return;
      }
      case "10": {
        const row={node:"10",type:"action",text:"\u041e\u0444\u043e\u0440\u043c\u0438\u0442\u044c \u0434\u043e\u0441\u0442\u0430\u0432\u043a\u0443"}; records.push(row);
        const changes={}; checkJson(changes);
        for(const [k,v] of Object.entries(changes))requireGroup(type(v)===type(read(target.data["order"],k)),"order"+": changed local data type "+k);
        for(const [k,v] of Object.entries(changes))own(target.data["order"],k,copy(v));
        row.event="ship"; target.events.push(row.event);
        pc="9"; continue;
      }
      case "12": {
        const row={node:"12",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: CANCELLED"}; records.push(row);
        row.target="CANCELLED"; target.control["order"]=row.target; return;
      }
      case "13": {
        const row={node:"13",type:"action",text:"\u0412\u0435\u0440\u043d\u0443\u0442\u044c \u0434\u0435\u043d\u044c\u0433\u0438"}; records.push(row);
        const changes={["refunded"]:true}; checkJson(changes);
        for(const [k,v] of Object.entries(changes))requireGroup(type(v)===type(read(target.data["order"],k)),"order"+": changed local data type "+k);
        for(const [k,v] of Object.entries(changes))own(target.data["order"],k,copy(v));
        row.event="refund"; target.events.push(row.event);
        pc="12"; continue;
      }
      case "14": {
        const row={node:"14",type:"action",text:"\u041f\u0440\u043e\u043f\u0443\u0441\u0442\u0438\u0442\u044c \u0432\u043e\u0437\u0432\u0440\u0430\u0442"}; records.push(row);
        const changes={}; checkJson(changes);
        for(const [k,v] of Object.entries(changes))requireGroup(type(v)===type(read(target.data["order"],k)),"order"+": changed local data type "+k);
        for(const [k,v] of Object.entries(changes))own(target.data["order"],k,copy(v));
        pc="12"; continue;
      }
      case "15": {
        const row={node:"15",type:"question",text:"\u0421\u043f\u0438\u0441\u0430\u043d\u0438\u0435 \u0441\u0443\u0449\u0435\u0441\u0442\u0432\u0443\u0435\u0442?"}; records.push(row);
        const yes=bool(read(e,"charged"));
        row.answer=yes?"да":"нет";
        pc=yes?"13":"14"; continue;
      }
      case "16": {
        const row={node:"16",type:"action",text:"\u0421\u043d\u044f\u0442\u044c \u0440\u0435\u0437\u0435\u0440\u0432"}; records.push(row);
        const changes={["released"]:true}; checkJson(changes);
        for(const [k,v] of Object.entries(changes))requireGroup(type(v)===type(read(target.data["order"],k)),"order"+": changed local data type "+k);
        for(const [k,v] of Object.entries(changes))own(target.data["order"],k,copy(v));
        row.event="release"; target.events.push(row.event);
        pc="15"; continue;
      }
      case "17": {
        const row={node:"17",type:"action",text:"\u041f\u0440\u043e\u043f\u0443\u0441\u0442\u0438\u0442\u044c \u0441\u043d\u044f\u0442\u0438\u0435 \u0440\u0435\u0437\u0435\u0440\u0432\u0430"}; records.push(row);
        const changes={}; checkJson(changes);
        for(const [k,v] of Object.entries(changes))requireGroup(type(v)===type(read(target.data["order"],k)),"order"+": changed local data type "+k);
        for(const [k,v] of Object.entries(changes))own(target.data["order"],k,copy(v));
        pc="15"; continue;
      }
      case "18": {
        const row={node:"18",type:"question",text:"\u0420\u0435\u0437\u0435\u0440\u0432 \u0441\u0443\u0449\u0435\u0441\u0442\u0432\u0443\u0435\u0442?"}; records.push(row);
        const yes=bool(read(e,"reserved"));
        row.answer=yes?"да":"нет";
        pc=yes?"16":"17"; continue;
      }
      case "20": {
        const row={node:"20",type:"action",text:"\u0418\u0442\u043e\u0433: shipped"}; records.push(row);
        row.outcome="shipped";
        const data={}; checkJson(data);
        own(target.results,"order",{outcome:row.outcome,data:copy(data)}); return;
      }
      case "22": {
        const row={node:"22",type:"action",text:"\u0418\u0442\u043e\u0433: cancelled"}; records.push(row);
        row.outcome="cancelled";
        const data={}; checkJson(data);
        own(target.results,"order",{outcome:row.outcome,data:copy(data)}); return;
      }
      default: throw Error("Unknown node: "+pc);
    }
  }
}

function handler_stock(target,args,snapshot,records,mode){
  let pc;
  switch(mode){
    case "CHECK": pc="6"; break;
    case "RESERVED": pc="8"; break;
    case "REJECTED": pc="10"; break;
    default: throw Error("Unknown mode: "+mode);
  }
  while(true){
    const e=groupEnv(target,args,"stock",snapshot);
    switch(pc){
      case "3": {
        const row={node:"3",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: RESERVED"}; records.push(row);
        row.target="RESERVED"; target.control["stock"]=row.target; return;
      }
      case "4": {
        const row={node:"4",type:"action",text:"\u0421\u043e\u0437\u0434\u0430\u0442\u044c \u0440\u0435\u0437\u0435\u0440\u0432"}; records.push(row);
        const changes={["reserved"]:true}; checkJson(changes);
        for(const [k,v] of Object.entries(changes))requireGroup(type(v)===type(read(target.data["stock"],k)),"stock"+": changed local data type "+k);
        for(const [k,v] of Object.entries(changes))own(target.data["stock"],k,copy(v));
        row.event="reserve"; target.events.push(row.event);
        pc="3"; continue;
      }
      case "5": {
        const row={node:"5",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: REJECTED"}; records.push(row);
        row.target="REJECTED"; target.control["stock"]=row.target; return;
      }
      case "6": {
        const row={node:"6",type:"question",text:"\u0422\u043e\u0432\u0430\u0440 \u0434\u043e\u0441\u0442\u0443\u043f\u0435\u043d?"}; records.push(row);
        const yes=bool(read(e,"available"));
        row.answer=yes?"да":"нет";
        pc=yes?"4":"5"; continue;
      }
      case "8": {
        const row={node:"8",type:"action",text:"\u0418\u0442\u043e\u0433: reserved"}; records.push(row);
        row.outcome="reserved";
        const data={["reserved"]:read(e,"reserved")}; checkJson(data);
        own(target.results,"stock",{outcome:row.outcome,data:copy(data)}); return;
      }
      case "10": {
        const row={node:"10",type:"action",text:"\u0418\u0442\u043e\u0433: rejected"}; records.push(row);
        row.outcome="rejected";
        const data={["reserved"]:read(e,"reserved")}; checkJson(data);
        own(target.results,"stock",{outcome:row.outcome,data:copy(data)}); return;
      }
      default: throw Error("Unknown node: "+pc);
    }
  }
}

function handler_payment(target,args,snapshot,records,mode){
  let pc;
  switch(mode){
    case "ATTEMPT": pc="9"; break;
    case "PAID": pc="11"; break;
    case "FAILED": pc="13"; break;
    default: throw Error("Unknown mode: "+mode);
  }
  while(true){
    const e=groupEnv(target,args,"payment",snapshot);
    switch(pc){
      case "3": {
        const row={node:"3",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: PAID"}; records.push(row);
        row.target="PAID"; target.control["payment"]=row.target; return;
      }
      case "4": {
        const row={node:"4",type:"action",text:"\u041f\u043e\u0434\u0442\u0432\u0435\u0440\u0434\u0438\u0442\u044c \u0441\u043f\u0438\u0441\u0430\u043d\u0438\u0435"}; records.push(row);
        const changes={["charged"]:true}; checkJson(changes);
        for(const [k,v] of Object.entries(changes))requireGroup(type(v)===type(read(target.data["payment"],k)),"payment"+": changed local data type "+k);
        for(const [k,v] of Object.entries(changes))own(target.data["payment"],k,copy(v));
        row.event="paid"; target.events.push(row.event);
        pc="3"; continue;
      }
      case "5": {
        const row={node:"5",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: ATTEMPT"}; records.push(row);
        row.target="ATTEMPT"; target.control["payment"]=row.target; return;
      }
      case "6": {
        const row={node:"6",type:"action",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: FAILED"}; records.push(row);
        row.target="FAILED"; target.control["payment"]=row.target; return;
      }
      case "7": {
        const row={node:"7",type:"question",text:"\u041e\u0441\u0442\u0430\u043b\u0438\u0441\u044c \u043f\u043e\u043f\u044b\u0442\u043a\u0438?"}; records.push(row);
        const yes=bool(op("lt",read(e,"attempt"),2));
        row.answer=yes?"да":"нет";
        pc=yes?"5":"6"; continue;
      }
      case "8": {
        const row={node:"8",type:"question",text:"\u041f\u043b\u0430\u0442\u0451\u0436 \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0451\u043d?"}; records.push(row);
        const yes=bool(op("at",read(e,"responses"),op("sub",read(e,"attempt"),1),false));
        row.answer=yes?"да":"нет";
        pc=yes?"4":"7"; continue;
      }
      case "9": {
        const row={node:"9",type:"action",text:"\u0423\u0447\u0435\u0441\u0442\u044c \u043f\u043e\u043f\u044b\u0442\u043a\u0443"}; records.push(row);
        const changes={["attempt"]:op("add",read(e,"attempt"),1)}; checkJson(changes);
        for(const [k,v] of Object.entries(changes))requireGroup(type(v)===type(read(target.data["payment"],k)),"payment"+": changed local data type "+k);
        for(const [k,v] of Object.entries(changes))own(target.data["payment"],k,copy(v));
        row.event="attempt"; target.events.push(row.event);
        pc="8"; continue;
      }
      case "11": {
        const row={node:"11",type:"action",text:"\u0418\u0442\u043e\u0433: paid"}; records.push(row);
        row.outcome="paid";
        const data={["attempts"]:read(e,"attempt"),["charged"]:read(e,"charged")}; checkJson(data);
        own(target.results,"payment",{outcome:row.outcome,data:copy(data)}); return;
      }
      case "13": {
        const row={node:"13",type:"action",text:"\u0418\u0442\u043e\u0433: failed"}; records.push(row);
        row.outcome="failed";
        const data={["attempts"]:read(e,"attempt"),["charged"]:read(e,"charged")}; checkJson(data);
        own(target.results,"payment",{outcome:row.outcome,data:copy(data)}); return;
      }
      default: throw Error("Unknown node: "+pc);
    }
  }
}

function checks_order(e,group){
  if(group==="invariants"){
    if(!bool((bool((bool(!bool(read(e,"released"))) || bool(read(e,"reserved")))) && bool((bool(!bool(read(e,"refunded"))) || bool(read(e,"charged")))))))return {actor:"order",group,property:"\u041a\u043e\u043c\u043f\u0435\u043d\u0441\u0430\u0446\u0438\u044f \u0442\u043e\u043b\u044c\u043a\u043e \u0441\u0443\u0449\u0435\u0441\u0442\u0432\u0443\u044e\u0449\u0435\u0433\u043e \u044d\u0444\u0444\u0435\u043a\u0442\u0430"};
  }
  if(group==="post"){
    if(!bool((bool(op("ne",read(e,"mode"),"CANCELLED")) || bool((bool(op("eq",read(e,"released"),read(e,"reserved"))) && bool(op("eq",read(e,"refunded"),read(e,"charged"))))))))return {actor:"order",group,property:"\u041e\u0442\u043c\u0435\u043d\u0430 \u0437\u0430\u0432\u0435\u0440\u0448\u0435\u043d\u0430 \u0442\u043e\u043b\u044c\u043a\u043e \u043f\u043e\u0441\u043b\u0435 \u043a\u043e\u043c\u043f\u0435\u043d\u0441\u0430\u0446\u0438\u0438"};
  }
  return null;
}

function checks_stock(e,group){
  if(group==="invariants"){
    if(!bool((bool(read(e,"available")) || bool(!bool(read(e,"reserved"))))))return {actor:"stock",group,property:"\u041d\u0435\u0442 \u0440\u0435\u0437\u0435\u0440\u0432\u0430 \u0431\u0435\u0437 \u0442\u043e\u0432\u0430\u0440\u0430"};
  }
  if(group==="post"){
  }
  return null;
}

function checks_payment(e,group){
  if(group==="invariants"){
    if(!bool(op("le",read(e,"attempt"),2)))return {actor:"payment",group,property:"\u041d\u0435 \u0431\u043e\u043b\u044c\u0448\u0435 \u0434\u0432\u0443\u0445 \u043f\u043e\u043f\u044b\u0442\u043e\u043a"};
  }
  if(group==="post"){
  }
  return null;
}

function checkGroup(e,group){
  if(group==="group-invariants"){
    if(!bool((bool(op("eq",op("count",read(e,"events"),"ship"),0)) || bool((bool(op("eq",op("at",op("at",read(e,"results"),"stock",JSON.parse("{}")),"outcome",null),"reserved")) && bool(op("eq",op("at",op("at",read(e,"results"),"payment",JSON.parse("{}")),"outcome",null),"paid")))))))return {actor:"order",group,property:"\u0414\u043e\u0441\u0442\u0430\u0432\u043a\u0430 \u0442\u043e\u043b\u044c\u043a\u043e \u043f\u043e\u0441\u043b\u0435 \u0434\u0432\u0443\u0445 \u0443\u0441\u043f\u0435\u0448\u043d\u044b\u0445 \u0440\u0435\u0437\u0443\u043b\u044c\u0442\u0430\u0442\u043e\u0432"};
    if(!bool((bool(op("le",op("count",read(e,"events"),"reserve"),1)) && bool(op("le",op("count",read(e,"events"),"paid"),1)) && bool(op("le",op("count",read(e,"events"),"ship"),1)) && bool(op("le",op("count",read(e,"events"),"release"),1)) && bool(op("le",op("count",read(e,"events"),"refund"),1)))))return {actor:"order",group,property:"\u041d\u0438 \u043e\u0434\u0438\u043d \u044d\u0444\u0444\u0435\u043a\u0442 \u043d\u0435 \u0432\u044b\u043f\u043e\u043b\u043d\u044f\u0435\u0442\u0441\u044f \u0434\u0432\u0430\u0436\u0434\u044b"};
    if(!bool((bool(op("le",op("count",read(e,"events"),"release"),op("count",read(e,"events"),"reserve"))) && bool(op("le",op("count",read(e,"events"),"refund"),op("count",read(e,"events"),"paid"))))))return {actor:"order",group,property:"\u041a\u043e\u043c\u043f\u0435\u043d\u0441\u0430\u0446\u0438\u044f \u0442\u043e\u043b\u044c\u043a\u043e \u0441\u043e\u0437\u0434\u0430\u043d\u043d\u043e\u0433\u043e \u044d\u0444\u0444\u0435\u043a\u0442\u0430"};
    if(!bool((bool(op("eq",op("at",read(e,"results"),"order",null),null)) || bool((bool(op("ne",op("at",read(e,"results"),"stock",null),null)) && bool(op("ne",op("at",read(e,"results"),"payment",null),null)))))))return {actor:"order",group,property:"\u0420\u043e\u0434\u0438\u0442\u0435\u043b\u044c \u0437\u0430\u0432\u0435\u0440\u0448\u0430\u0435\u0442\u0441\u044f \u0442\u043e\u043b\u044c\u043a\u043e \u043f\u043e\u0441\u043b\u0435 \u0440\u0430\u0431\u043e\u0442\u043d\u0438\u043a\u043e\u0432"};
  }
  if(group==="group-post"){
    if(!bool((bool(op("ne",op("at",op("at",read(e,"results"),"order"),"outcome"),"cancelled")) || bool((bool(op("eq",op("at",read(e,"shared"),"reserved"),op("at",read(e,"shared"),"released"))) && bool(op("eq",op("at",read(e,"shared"),"charged"),op("at",read(e,"shared"),"refunded"))))))))return {actor:"order",group,property:"\u041e\u0442\u043c\u0435\u043d\u0430 \u043d\u0435 \u043e\u0441\u0442\u0430\u0432\u043b\u044f\u0435\u0442 \u0440\u0435\u0437\u0435\u0440\u0432 \u0438\u043b\u0438 \u0441\u043f\u0438\u0441\u0430\u043d\u0438\u0435"};
    if(!bool((bool(op("ne",op("at",op("at",read(e,"results"),"order"),"outcome"),"shipped")) || bool((bool(op("eq",op("count",read(e,"events"),"ship"),1)) && bool(op("eq",op("count",read(e,"events"),"refund"),0)) && bool(op("eq",op("count",read(e,"events"),"release"),0)))))))return {actor:"order",group,property:"\u0423\u0441\u043f\u0435\u0445 \u043d\u0435 \u043a\u043e\u043c\u043f\u0435\u043d\u0441\u0438\u0440\u043e\u0432\u0430\u043d"};
  }
  return null;
}

const machineHandlers={["order"]:handler_order,["stock"]:handler_stock,["payment"]:handler_payment};

const machineChecks={["order"]:checks_order,["stock"]:checks_stock,["payment"]:checks_payment};


export {groupFailure,groupTerminal,groupSuccessors,canonical,cycleTrace,domain,copy,type,read,bool,op,eq,checkJson,own};
