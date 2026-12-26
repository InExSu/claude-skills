// Generated native DRAKON composition v1. Do not edit.

// Parent/child/runtime SHA-256: 59e389be25c144e2c8ef201dec0500d6f2ae13b61e73c716292e87323f092f74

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


const spec=JSON.parse("{\"parent\":\"pipeline\",\"groupName\":\"concurrent_fulfillment\",\"coordinator\":\"order\",\"states\":[\"CANCEL\",\"NEW\",\"PROCESS\",\"REPORT_CANCEL\",\"REPORT_SUCCESS\",\"SUCCESS\"],\"workers\":[\"order\",\"stock\",\"payment\"],\"outputTypes\":{\"attempts\":\"int\",\"reserved\":\"bool\",\"refunded\":\"bool\"},\"domains\":{\"available\":[false,true],\"responses\":[[],[true],[false,true],[false,false]]},\"inputs\":{\"available\":\"bool\",\"responses\":\"list\"},\"initial\":{\"attempts\":0},\"start\":\"NEW\",\"label\":\"fulfillment\",\"insertion\":\"9\",\"afterInsertion\":\"8\"}");

function parentEntry(mode){switch(mode){
  case "NEW": return "4";
  case "PROCESS": return "9";
  case "REPORT_SUCCESS": return "13";
  case "REPORT_CANCEL": return "17";
  case "SUCCESS": return "19";
  case "CANCEL": return "21";
  default: throw Error("Unknown parent mode: "+mode);
}}
function parentNode(frame,args,budget){const e=parentEnv(frame,args);switch(frame.pc){
  case "3": {
    const row=recordParent(frame,budget,"action",{node:"3",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: PROCESS"});
    row.target="PROCESS"; frame.mode=row.target; frame.pc=null;
    return parentViolation(frame,args);
  }
  case "4": {
    const row=recordParent(frame,budget,"action",{node:"4",text:"\u041f\u0440\u0438\u043d\u044f\u0442\u044c \u0437\u0430\u044f\u0432\u043a\u0443"});
    const changes={};checkJson(changes);
    for(const [k,v] of Object.entries(changes))requireCompose(type(v)===type(read(frame.data,k)),k+": changed parent data type");
    for(const [k,v] of Object.entries(changes))own(frame.data,k,copy(v));
    row.event="accepted"; frame.events.push(row.event);
    frame.pc="3";
    return parentViolation(frame,args);
  }
  case "6": {
    const row=recordParent(frame,budget,"action",{node:"6",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: REPORT_SUCCESS"});
    row.target="REPORT_SUCCESS"; frame.mode=row.target; frame.pc=null;
    return parentViolation(frame,args);
  }
  case "7": {
    const row=recordParent(frame,budget,"action",{node:"7",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: REPORT_CANCEL"});
    row.target="REPORT_CANCEL"; frame.mode=row.target; frame.pc=null;
    return parentViolation(frame,args);
  }
  case "8": {
    const row=recordParent(frame,budget,"question",{node:"8",text:"\u041e\u0442\u0433\u0440\u0443\u0437\u043a\u0430 \u0441\u043e\u0441\u0442\u043e\u044f\u043b\u0430\u0441\u044c?"});
    const yes=bool(op("eq",op("at",op("at",read(e,"results"),"fulfillment"),"outcome"),"shipped"));
    row.answer=yes?"да":"нет";
    frame.pc=yes?"6":"7"; return null;
  }
  case "9": {
    const row=recordParent(frame,budget,"insertion",{node:"9",text:"fulfillment"});
    requireCompose(!Object.hasOwn(frame.results,"fulfillment"),"Repeated group activation unsupported");
    const childArgs={["available"]:read(e,"available"),["responses"]:read(e,"responses")}; checkJson(childArgs);
    return {status:"group",args:copy(childArgs)};
  }
  case "11": {
    const row=recordParent(frame,budget,"action",{node:"11",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: SUCCESS"});
    row.target="SUCCESS"; frame.mode=row.target; frame.pc=null;
    return parentViolation(frame,args);
  }
  case "12": {
    const row=recordParent(frame,budget,"action",{node:"12",text:"\u0421\u043e\u043e\u0431\u0449\u0438\u0442\u044c \u043e\u0431 \u043e\u0442\u043f\u0440\u0430\u0432\u043a\u0435"});
    const changes={};checkJson(changes);
    for(const [k,v] of Object.entries(changes))requireCompose(type(v)===type(read(frame.data,k)),k+": changed parent data type");
    for(const [k,v] of Object.entries(changes))own(frame.data,k,copy(v));
    row.event="notify-shipped"; frame.events.push(row.event);
    frame.pc="11";
    return parentViolation(frame,args);
  }
  case "13": {
    const row=recordParent(frame,budget,"action",{node:"13",text:"\u0417\u0430\u0444\u0438\u043a\u0441\u0438\u0440\u043e\u0432\u0430\u0442\u044c \u0447\u0438\u0441\u043b\u043e \u043f\u043e\u043f\u044b\u0442\u043e\u043a"});
    const changes={["attempts"]:op("at",op("at",op("at",read(e,"results"),"fulfillment"),"data"),"attempts")};checkJson(changes);
    for(const [k,v] of Object.entries(changes))requireCompose(type(v)===type(read(frame.data,k)),k+": changed parent data type");
    for(const [k,v] of Object.entries(changes))own(frame.data,k,copy(v));
    frame.pc="12";
    return parentViolation(frame,args);
  }
  case "15": {
    const row=recordParent(frame,budget,"action",{node:"15",text:"\u041f\u0435\u0440\u0435\u0445\u043e\u0434: CANCEL"});
    row.target="CANCEL"; frame.mode=row.target; frame.pc=null;
    return parentViolation(frame,args);
  }
  case "16": {
    const row=recordParent(frame,budget,"action",{node:"16",text:"\u0421\u043e\u043e\u0431\u0449\u0438\u0442\u044c \u043e\u0431 \u043e\u0442\u043a\u0430\u0437\u0435"});
    const changes={};checkJson(changes);
    for(const [k,v] of Object.entries(changes))requireCompose(type(v)===type(read(frame.data,k)),k+": changed parent data type");
    for(const [k,v] of Object.entries(changes))own(frame.data,k,copy(v));
    row.event="notify-cancelled"; frame.events.push(row.event);
    frame.pc="15";
    return parentViolation(frame,args);
  }
  case "17": {
    const row=recordParent(frame,budget,"action",{node:"17",text:"\u0417\u0430\u0444\u0438\u043a\u0441\u0438\u0440\u043e\u0432\u0430\u0442\u044c \u0447\u0438\u0441\u043b\u043e \u043f\u043e\u043f\u044b\u0442\u043e\u043a"});
    const changes={["attempts"]:op("at",op("at",op("at",read(e,"results"),"fulfillment"),"data"),"attempts")};checkJson(changes);
    for(const [k,v] of Object.entries(changes))requireCompose(type(v)===type(read(frame.data,k)),k+": changed parent data type");
    for(const [k,v] of Object.entries(changes))own(frame.data,k,copy(v));
    frame.pc="16";
    return parentViolation(frame,args);
  }
  case "19": {
    const row=recordParent(frame,budget,"action",{node:"19",text:"\u0418\u0442\u043e\u0433: reported_shipped"});
    const violation=parentFailure(frame,args,"post");if(violation)return {status:"violation",violation};
    const data={["attempts"]:read(e,"attempts")};checkJson(data);row.result="reported_shipped";
    return {status:"ok",outcome:row.result,data:copy(data)};
  }
  case "21": {
    const row=recordParent(frame,budget,"action",{node:"21",text:"\u0418\u0442\u043e\u0433: reported_cancelled"});
    const violation=parentFailure(frame,args,"post");if(violation)return {status:"violation",violation};
    const data={["attempts"]:read(e,"attempts")};checkJson(data);row.result="reported_cancelled";
    return {status:"ok",outcome:row.result,data:copy(data)};
  }
  default: throw Error("Unknown parent node: "+frame.pc);
}}

function checkParent(e,group){
  if(group==="parent-invariants"){
    if(!bool((bool(op("eq",op("add",op("count",read(e,"events"),"notify-shipped"),op("count",read(e,"events"),"notify-cancelled")),0)) || bool(op("ne",op("at",read(e,"results"),"fulfillment",null),null)))))return {actor:"pipeline",group,property:"\u0421\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u0435 \u0442\u043e\u043b\u044c\u043a\u043e \u043f\u043e\u0441\u043b\u0435 \u0432\u043e\u0437\u0432\u0440\u0430\u0442\u0430 \u0433\u0440\u0443\u043f\u043f\u044b"};
    if(!bool(op("le",op("add",op("count",read(e,"events"),"notify-shipped"),op("count",read(e,"events"),"notify-cancelled")),1)))return {actor:"pipeline",group,property:"\u041d\u0435 \u0431\u043e\u043b\u044c\u0448\u0435 \u043e\u0434\u043d\u043e\u0433\u043e \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u044f"};
  }
  if(group==="parent-post"){
    if(!bool(op("eq",op("eq",read(e,"mode"),"SUCCESS"),op("eq",op("at",op("at",read(e,"results"),"fulfillment"),"outcome"),"shipped"))))return {actor:"pipeline",group,property:"\u0418\u0442\u043e\u0433 \u0441\u043e\u043e\u0442\u0432\u0435\u0442\u0441\u0442\u0432\u0443\u0435\u0442 \u0440\u0435\u0430\u043b\u044c\u043d\u043e\u043c\u0443 \u0440\u0435\u0437\u0443\u043b\u044c\u0442\u0430\u0442\u0443 \u0433\u0440\u0443\u043f\u043f\u044b"};
    if(!bool(op("eq",read(e,"attempts"),op("at",op("at",op("at",read(e,"results"),"fulfillment"),"data"),"attempts"))))return {actor:"pipeline",group,property:"\u0427\u0438\u0441\u043b\u043e \u043f\u043e\u043f\u044b\u0442\u043e\u043a \u043f\u0435\u0440\u0435\u0434\u0430\u043d\u043e \u0440\u043e\u0434\u0438\u0442\u0435\u043b\u044e"};
    if(!bool(op("eq",op("add",op("count",read(e,"events"),"notify-shipped"),op("count",read(e,"events"),"notify-cancelled")),1)))return {actor:"pipeline",group,property:"\u0420\u043e\u0432\u043d\u043e \u043e\u0434\u043d\u043e \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u0435"};
  }
  return null;
}

function groupExports(e){const data={};
  const v_1=op("at",op("at",op("at",read(e,"results"),"payment"),"data"),"attempts");
  requireCompose(type(v_1)==="int","attempts"+": group output type mismatch");own(data,"attempts",copy(v_1));
  const v_3=op("at",read(e,"shared"),"reserved");
  requireCompose(type(v_3)==="bool","reserved"+": group output type mismatch");own(data,"reserved",copy(v_3));
  const v_5=op("at",read(e,"shared"),"refunded");
  requireCompose(type(v_5)==="bool","refunded"+": group output type mismatch");own(data,"refunded",copy(v_5));
  checkJson(data);return data;}

