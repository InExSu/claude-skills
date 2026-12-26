import {readFileSync} from 'node:fs';
import {run} from './generated/machines.mjs';
try{
    const max=process.argv.length===3?Number(process.argv[2]):1000;
    if(process.argv.length>3)throw Error('Usage: node cli.mjs [max-steps] < input.json');
    const raw=readFileSync(0,'utf8');
    const input=JSON.parse(raw);
    // Validate original JSON number spelling after syntax validation.
    // The first alternative consumes entire quoted strings (including escapes);
    // only the second captures unquoted number literals, at every nesting level.
    const tokens=/"(?:[^"\\]|\\[\s\S])*"|(-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)/g;
    for(const [,number] of raw.matchAll(tokens)){
        if(number!==undefined&&/[.eE]/.test(number))throw Error('JSON requires integer literals, not decimals or exponent notation');
    }
    const result=run(input,max);
    console.log(JSON.stringify(result));
    process.exitCode={ok:0,counterexample:1,error:2,incomplete:3}[result.status];
}catch(e){console.log(JSON.stringify({status:'error',message:String(e.message)}));process.exitCode=2;}
