import {readFileSync} from 'node:fs';
import {validate,check,replay} from './generated/group.mjs';
function strictJSON(raw){
    if(raw.length>1_000_000)throw Error('JSON input too large');
    const value=JSON.parse(raw);
    // Syntax has been validated. Consume full strings first, then reject
    // fractional/exponent or unsafe integer tokens, and repeated object keys.
    const tokens=raw.match(/"(?:[^"\\]|\\[\s\S])*"|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|true|false|null|[\[\]{},:]/g)||[];
    const contexts=[];
    for(let i=0;i<tokens.length;i++){
        const t=tokens[i];
        if(t==='{')contexts.push(new Set());
        else if(t==='[')contexts.push(null);
        else if(t==='}'||t===']')contexts.pop();
        else if(t.startsWith('"')&&tokens[i+1]===':'){
            const key=JSON.parse(t),obj=contexts.at(-1);
            if(obj.has(key))throw Error('Duplicate JSON key: '+key);obj.add(key);
        }else if(/^[-0-9]/.test(t)){
            if(/[.eE]/.test(t)||!Number.isSafeInteger(Number(t)))throw Error('JSON requires safe integer literals');
        }
        if(contexts.length>32)throw Error('JSON depth exceeds 32');
    }
    return value;
}
function integer(v){
    if(!/^\d+$/.test(v)||!Number.isSafeInteger(Number(v)))throw Error('Expected integer limit');
    return Number(v);
}
try{
    const [cmd,...args]=process.argv.slice(2);let result;
    if(cmd==='validate'&&args.length===0)result=validate();
    else if(cmd==='check'){
        let maxRuns=1000,maxConfigs=10000,coverage=false,requireCoverage=false;const seen=new Set();
        for(let i=0;i<args.length;i++){
            if(seen.has(args[i]))throw Error('Repeated option');
            seen.add(args[i]);
            if(args[i]==='--max-runs')maxRuns=integer(args[++i]);
            else if(args[i]==='--max-configs')maxConfigs=integer(args[++i]);
            else if(args[i]==='--coverage')coverage=true;
            else if(args[i]==='--require-coverage')requireCoverage=true;
            else throw Error('Unknown option');
        }
        result=check(maxRuns,maxConfigs,{coverage,requireCoverage});
    }else if(cmd==='replay'&&args.length<=1){
        const evidence=strictJSON(readFileSync(args[0]||0,'utf8')),ce=evidence.counterexample||evidence;
        result={status:'ok',...replay(ce.input,ce.trace)};
    }else throw Error('Usage: node cli.mjs validate|check [--max-runs N] [--max-configs N] [--coverage|--require-coverage]|replay [counterexample.json]');
    console.log(JSON.stringify(result));
    process.exitCode={ok:0,safe:0,violation:1,deadlock:1,cycle:1,unreachable:1,error:2,incomplete:3}[result.status];
}catch(e){console.log(JSON.stringify({status:'error',message:String(e.message)}));process.exitCode=2;}
