// Opt-in v1 composition. Child graph handlers and typed expression helpers
// are the actual generated concurrent group, not a second interpreter.
import {initial as childInitial,replay as childReplay,
    groupFailure,groupTerminal,groupSuccessors,canonical,cycleTrace,domain,
    copy,type,read,bool,op,eq,checkJson,own} from './child.mjs';

function requireCompose(ok,msg){if(!ok)throw Error(msg);}
class Exhausted extends Error{}
class Budget{
    constructor(limit){requireCompose(Number.isSafeInteger(limit)&&limit>=1,'max-work must be positive');this.limit=limit;this.used=0;}
    get left(){return this.limit-this.used;}
    take(n=1){if(n>this.left)throw new Exhausted();this.used+=n;}
}
function parentInitial(args){
    checkJson(args);
    requireCompose(args!==null&&typeof args==='object'&&!Array.isArray(args)&&
        eq(Object.keys(args).sort(),Object.keys(spec.inputs).sort()),'Input keys must match parent contract');
    for(const [k,t] of Object.entries(spec.inputs))requireCompose(type(read(args,k))===t,k+': invalid parent input type');
    return {mode:spec.start,data:copy(spec.initial),results:{},events:[],trace:[],pc:null};
}
function parentEnv(frame,args,events=frame.events){
    return {...args,...frame.data,mode:frame.mode,results:frame.results,events};
}
function parentFailure(frame,args,group='invariants',events=frame.events){
    return checkParent(parentEnv(frame,args,events),'parent-'+group);
}
function parentViolation(frame,args){const violation=parentFailure(frame,args);return violation?{status:'violation',violation}:null;}
function recordParent(frame,budget,kind,extra={}){
    budget.take();const row={machine:spec.parent,mode:frame.mode,kind,...extra};frame.trace.push(row);return row;
}
function drive(frame,args,budget){
    if(!frame.trace.length){recordParent(frame,budget,'enter');const p=parentViolation(frame,args);if(p)return p;}
    while(true){
        if(frame.pc===null){recordParent(frame,budget,'dispatch');frame.pc=parentEntry(frame.mode);}
        const step=parentNode(frame,args,budget);if(step)return step;
    }
}
function childFailure(frame,args,childArgs,state){
    return groupFailure(state,childArgs)||parentFailure(frame,args,'invariants',[...frame.events,...state.events]);
}
// Versioned BFS adapter: actual child successors, terminal predicate,
// canonical identity, cycle detector and replay reused from generated #18.
// Adds parent boundary invariant and one witness per terminal configuration.
function exploreChild(frame,args,childArgs,limit){
    const start=childInitial(childArgs),id=canonical(start);
    const states=new Map([[id,start]]),paths=new Map([[id,[]]]),edges=new Map();
    const queue=[id],outcomes=[],terminal_traces=[];
    let cursor=0,truncated=false,edgeCount=0;
    while(cursor<queue.length){
        const fingerprint=queue[cursor++],state=states.get(fingerprint),trace=paths.get(fingerprint);
        edges.set(fingerprint,[]);
        if(childFailure(frame,args,childArgs,state))return {status:'violation',trace,state,visited:states.size,transitions:edgeCount};
        if(groupTerminal(state)){outcomes.push(state);terminal_traces.push(trace);continue;}
        const options=[...groupSuccessors(state,childArgs)];
        if(!options.length)return {status:'deadlock',trace,state,visited:states.size,transitions:edgeCount};
        for(const [label,target] of options){
            const dest=canonical(target);
            if(!states.has(dest)){
                if(states.size>=limit){truncated=true;continue;}
                states.set(dest,target);paths.set(dest,[...trace,label]);queue.push(dest);
            }
            edges.get(fingerprint).push([label,dest]);edgeCount++;
        }
    }
    const lasso=cycleTrace(edges,paths);
    if(lasso){
        const [trace,cycle_start,repeated]=lasso;
        return {status:'cycle',trace,cycle_start,state:states.get(repeated),visited:states.size,transitions:edgeCount,incomplete:truncated};
    }
    return {status:truncated?'incomplete':'safe',visited:states.size,transitions:edgeCount,outcomes,terminal_traces};
}
function childWitness(frame,args,childArgs,schedule){
    const witness=childReplay(childArgs,schedule);
    witness.parent_waiting=copy({mode:frame.mode,data:frame.data,results:frame.results,events:frame.events});
    const states=[childInitial(childArgs),...witness.steps.map(s=>s.after)];
    const seen=new Map();let cycleAt=null;
    for(let i=0;i<states.length;i++){
        const state=states[i],violation=childFailure(frame,args,childArgs,state);
        if(violation){
            requireCompose(i===states.length-1,'Cannot continue schedule beyond violation');
            return [witness,{status:'violation',violation}];
        }
        const fingerprint=canonical(state);
        if(seen.has(fingerprint)&&i===states.length-1)cycleAt=seen.get(fingerprint);
        if(!seen.has(fingerprint))seen.set(fingerprint,i);
    }
    const state=witness.state;
    if(groupTerminal(state))return [witness,{status:'ok'}];
    if(cycleAt!==null)return [witness,{status:'cycle',cycle_start:cycleAt}];
    if(![...groupSuccessors(state,childArgs)].length)return [witness,{status:'deadlock'}];
    return [witness,{status:'incomplete',limit:'schedule-ended'}];
}
function resume(frame,args,child,budget){
    requireCompose(groupTerminal(child.state),'Group must finish before parent resumes');
    const data=groupExports({results:child.state.results,shared:child.state.shared,input:child.input});
    const result={outcome:child.state.results[spec.coordinator].outcome,data};
    recordParent(frame,budget,'child_return',{node:frame.pc,child:spec.label,outcome:result.outcome});
    frame.events.push(...child.state.events);own(frame.results,spec.label,result);
    requireCompose(frame.pc===spec.insertion,'Wrong insertion continuation');
    frame.pc=spec.afterInsertion;
    return parentViolation(frame,args)||drive(frame,args,budget);
}
function route(frame,args,result,schedule=null,child=null){
    return {input:args,schedule,trace:frame.trace,events:frame.events,
        parent:{mode:frame.mode,data:frame.data,results:frame.results},child,...result};
}
export function replay(args,schedule,maxWork=10000){
    requireCompose(Array.isArray(schedule),'A concrete schedule array is required');
    const budget=new Budget(maxWork),frame=parentInitial(args);let child=null;
    try{
        const phase=drive(frame,args,budget);
        if(phase.status!=='group'){requireCompose(!schedule.length,'Parent never invoked group');return route(frame,args,phase,schedule);}
        budget.take(1+schedule.length);
        let result;[child,result]=childWitness(frame,args,phase.args,schedule);
        if(result.status!=='ok'){frame.events.push(...child.state.events);return route(frame,args,result,schedule,child);}
        return route(frame,args,resume(frame,args,child,budget),schedule,child);
    }catch(e){
        if(e instanceof Exhausted)return route(frame,args,{status:'incomplete',limit:'max-work'},schedule,child);
        throw e;
    }
}
function* inputs(keys=Object.keys(spec.domains),i=0,row={}){
    if(i===keys.length){yield row;return;}
    const k=keys[i];for(const x of domain(spec.domains[k]))yield* inputs(keys,i+1,{...row,[k]:x});
}
export function check(maxRuns=1000,maxWork=10000){
    requireCompose(Number.isSafeInteger(maxRuns)&&maxRuns>=1,'max-runs must be positive');
    const budget=new Budget(maxWork);let runs=0,configs=0,transitions=0,continuations=0;
    const outcomes={},examples={};
    const summary=(status,extra={})=>({status,runs,work:budget.used,configs,transitions,continuations,outcomes,...extra});
    const accept=r=>{
        continuations++;const outcome=r.outcome;
        own(outcomes,outcome,(Object.hasOwn(outcomes,outcome)?outcomes[outcome]:0)+1);
        if(!Object.hasOwn(examples,outcome))own(examples,outcome,r);
    };
    for(const args of inputs()){
        if(runs>=maxRuns)return summary('incomplete',{limit:'max-runs'});
        runs++;const frame=parentInitial(args);
        let current=frame,currentSchedule=null,currentChild=null;
        try{
            const phase=drive(frame,args,budget);
            if(phase.status!=='group'){
                const r=route(frame,args,phase,[]);
                if(phase.status!=='ok')return summary(phase.status,{counterexample:r});
                accept(r);continue;
            }
            const childArgs=phase.args;
            if(budget.left<1)throw new Exhausted();
            const report=exploreChild(frame,args,childArgs,budget.left);
            budget.take(report.visited);configs+=report.visited;transitions+=report.transitions;
            if(report.status!=='safe'){
                if(Object.hasOwn(report,'trace')){
                    const [child,failure]=childWitness(frame,args,childArgs,report.trace);
                    frame.events.push(...child.state.events);
                    return summary(failure.status,{counterexample:route(frame,args,failure,report.trace,child)});
                }
                return summary('incomplete',{limit:'max-work',prefix:route(frame,args,{status:'incomplete',limit:'max-work'})});
            }
            requireCompose(report.outcomes.length===report.terminal_traces.length,'Missing terminal witness');
            for(let i=0;i<report.outcomes.length;i++){
                const terminal=report.outcomes[i],schedule=report.terminal_traces[i],branch=copy(frame);
                current=branch;currentSchedule=schedule;currentChild=null;
                const [child,childStatus]=childWitness(branch,args,childArgs,schedule);
                requireCompose(childStatus.status==='ok'&&eq(child.state,terminal),'Terminal witness differs from exploration');
                currentChild=child;
                const result=resume(branch,args,child,budget),r=route(branch,args,result,schedule,child);
                if(result.status!=='ok')return summary(result.status,{counterexample:r});
                accept(r);
            }
        }catch(e){
            if(e instanceof Exhausted)return summary('incomplete',{limit:'max-work',prefix:route(current,args,{status:'incomplete',limit:'max-work'},currentSchedule,currentChild)});
            throw e;
        }
    }
    return summary('safe',{examples});
}
export function validate(){return {status:'ok',parent:spec.parent,group:spec.groupName,states:spec.states,workers:spec.workers,outputs:spec.outputTypes};}
