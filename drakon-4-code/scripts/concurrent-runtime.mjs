// Runtime for generated concurrent groups. Shared with hierarchy: copy, eq,
// checkJson, type, read, bool, op. The generated handlers contain graph flow.
function ownSet(o,k,v) {
    Object.defineProperty(o,k,{value:v,writable:true,enumerable:true,configurable:true});
}
function refreshShared(s) {
    s.shared=Object.fromEntries(Object.entries(SPEC.shared).map(([alias,b])=>
        [alias,copy(read(read(s.data,b.owner),b.slot))]));
}
function environment(s,args,name,snapshot=s.shared) {
    const inputs=Object.fromEntries(Object.entries(read(SPEC.bindings,name)).map(([k,b])=>
        [k,Object.hasOwn(b,'input')?read(args,b.input):read(snapshot,b.shared)]));
    const results=Object.fromEntries((Object.hasOwn(SPEC.reads,name)?SPEC.reads[name]:[]).filter(n=>Object.hasOwn(s.results,n)).map(n=>[n,s.results[n]]));
    return {...inputs,...read(s.data,name),mode:read(s.control,name),results,events:s.events};
}
function applyData(s,name,changes) {
    const data=read(s.data,name);
    for(const [k,v] of Object.entries(changes)){
        checkJson(v);
        if(type(read(data,k))!==type(v))throw Error(name+': changed type '+k);
    }
    for(const [k,v] of Object.entries(changes))ownSet(data,k,copy(v));
}
export function initial(args) {
    checkJson(args);
    if(args===null||typeof args!=='object'||Array.isArray(args)||
        Object.keys(args).length!==SPEC.domainKeys.length||!SPEC.domainKeys.every(k=>Object.hasOwn(args,k)))throw Error('Input keys must match domains');
    const s={control:{},data:{},results:{},events:[]};
    for(const name of SPEC.names){
        const m=read(SPEC.machines,name);
        ownSet(s.control,name,m.start);
        ownSet(s.data,name,copy(m.initial));
        for(const [arg,b] of Object.entries(read(SPEC.bindings,name))){
            if(Object.hasOwn(b,'input')&&type(read(args,b.input))!==read(m.inputs,arg))
                throw Error(name+': invalid input type '+arg);
        }
    }
    refreshShared(s);
    return s;
}
export function terminal(s) {
    return SPEC.names.every(n=>Object.hasOwn(s.results,n));
}
export function propertyFailure(s,args) {
    for(const name of SPEC.names){
        const env=environment(s,args,name), check=read(PROPERTIES,name);
        const p=check(env,'invariants');
        if(p!==null)return {actor:name,group:'invariants',property:p};
        if(Object.hasOwn(s.results,name)){
            const q=check(env,'post');
            if(q!==null)return {actor:name,group:'post',property:q};
        }
    }
    const e={...s,input:args};
    const p=groupProperty(e,'invariants');
    if(p!==null)return {actor:SPEC.root,group:'group-invariants',property:p};
    if(terminal(s)){
        const q=groupProperty(e,'post');
        if(q!==null)return {actor:SPEC.root,group:'group-post',property:q};
    }
    return null;
}
export function transition(s,args,name) {
    const handler=read(HANDLERS,name);
    if(Object.hasOwn(s.results,name))return null;
    const target=copy(s), mode=read(s.control,name), records=[];
    handler(target,args,s.shared,mode,records);
    refreshShared(target);
    if((Object.hasOwn(SPEC.waits,name)?SPEC.waits[name]:[]).includes(mode)&&eq(target,s))return null;
    return [target,records];
}
export function successors(s,args) {
    const edges=[];
    for(const name of SPEC.names){
        const step=transition(s,args,name);
        if(step!==null)edges.push([name+':'+read(s.control,name),step[0]]);
    }
    return edges;
}
export function replay(args,trace) {
    let state=initial(args);
    const steps=[];
    for(const label of trace){
        if(propertyFailure(state,args))throw Error('Cannot continue replay after a violation');
        if(typeof label!=='string'||!label.includes(':'))throw Error('Invalid transition ID');
        const [name,mode]=label.split(':');
        if(!Object.hasOwn(HANDLERS,name)||read(state.control,name)!==mode||label!==name+':'+mode)
            throw Error('Disabled transition: '+label);
        const step=transition(state,args,name);
        if(step===null)throw Error('Disabled transition: '+label);
        const [target,nodes]=step;
        steps.push({actor:name,mode,nodes,before:state,after:target});
        state=target;
    }
    return {input:args,trace,steps,state,violation:propertyFailure(state,args)};
}
