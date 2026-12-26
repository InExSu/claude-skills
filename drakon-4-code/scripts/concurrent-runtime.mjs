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
