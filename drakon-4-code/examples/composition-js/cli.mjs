import {readFileSync} from 'node:fs';
import {validate,check,replay} from './generated/composition.mjs';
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
        let maxRuns=1000,maxWork=10000;const seen=new Set();
        for(let i=0;i<args.length;i+=2){
            if(seen.has(args[i]))throw Error('Repeated option');
            seen.add(args[i]);
            if(args[i]==='--max-runs')maxRuns=integer(args[i+1]);
            else if(args[i]==='--max-work')maxWork=integer(args[i+1]);
            else throw Error('Unknown option');
        }
        result=check(maxRuns,maxWork);
    }else if(cmd==='replay'){
        let file=null,maxWork=10000,seenWork=false;
        for(let i=0;i<args.length;i++){
            if(args[i]==='--max-work'&&!seenWork){seenWork=true;maxWork=integer(args[++i]);}
            else if(!args[i].startsWith('--')&&file===null)file=args[i];
            else throw Error('Unexpected replay argument');
        }
        const evidence=strictJSON(readFileSync(file||0,'utf8')),ce=evidence.counterexample||evidence;
        result=replay(ce.input,ce.schedule,maxWork);
    }else throw Error('Usage: node cli.mjs validate|check [--max-runs N] [--max-work N]|replay [counterexample.json] [--max-work N]');
    console.log(JSON.stringify(result));
    process.exitCode={ok:0,safe:0,violation:1,deadlock:1,cycle:1,error:2,incomplete:3}[result.status];
}catch(e){console.log(JSON.stringify({status:'error',message:String(e.message)}));process.exitCode=2;}
