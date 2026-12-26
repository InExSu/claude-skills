// Fixed offline runtime for generated synchronous hierarchical machines.
export const copy = x => structuredClone(x);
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
export function type(x) {
    if(x===null)return 'null';
    if(typeof x==='boolean')return 'bool';
    if(Number.isSafeInteger(x))return 'int';
    if(typeof x==='string')return 'str';
    if(Array.isArray(x))return 'list';
    if(object(x))return 'object';
    throw Error('Unsupported value type');
}
export function read(o,k) {
    if(!Object.hasOwn(o,k))throw Error('Undefined key: '+k);
    return o[k];
}
export function bool(x) {
    if(typeof x!=='boolean')throw Error('Guard must be boolean');
    return x;
}
export function op(name,...a) {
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
export function frame(machine,inputs,contract,data,mode,path,check){
    checkJson(inputs);
    if(!object(inputs)||!eq(Object.keys(inputs).sort(),Object.keys(contract).sort()))throw Error(machine+': input keys');
    for(const [k,t] of Object.entries(contract))if(type(inputs[k])!==t)throw Error(machine+': invalid input type '+k);
    return {machine,inputs:copy(inputs),data:copy(data),mode,path,results:{},check};
}
export function env(f,c) {return {...f.inputs,...f.data,mode:f.mode,results:f.results,events:c.events};}
export function patch(f,changes){
    for(const [k,v] of Object.entries(changes)){
        checkJson(v);
        if(type(read(f.data,k))!==type(v))throw Error(f.machine+': changed type '+k);
    }
    Object.assign(f.data,copy(changes));
}
export function property(f,c,group,name,value){
    if(!bool(value))throw new Violation(f.machine,group,name);
}
export function checkpoint(c){for(const f of c.frames)f.check(f,c,'invariants');}
export function record(c,f,kind,extra={}){
    if(c.trace.length>=c.maxSteps)throw new Bound();
    const row={machine:f.machine,path:f.path,mode:f.mode,kind,...extra};c.trace.push(row);return row;
}
export function enter(c,f){c.frames.push(f);record(c,f,'enter');checkpoint(c);}
export function finish(c,f,row,outcome,outputs){f.check(f,c,'post');const data=outputs();checkJson(data);row.result=outcome;c.frames.pop();return {outcome,data:copy(data)};}
export function execute(root,input,maxSteps=1000){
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
