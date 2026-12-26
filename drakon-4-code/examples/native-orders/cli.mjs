import {readFileSync} from 'node:fs';
import {run} from './generated/orders.mjs';

// Example-specific input contract only. No workflow decisions or effects.
function validateInput(input){
    if (!input || typeof input!=='object' || Array.isArray(input) ||
        Object.keys(input).length!==1 || !Array.isArray(input.orders))
        throw Error('Expected {orders: [...]}');
    for(const order of input.orders){
        if(!order || typeof order!=='object' || Array.isArray(order) ||
            Object.keys(order).sort().join(',')!=='need,paid,responses' ||
            typeof order.paid!=='boolean' ||
            !Number.isSafeInteger(order.need) || order.need<=0 ||
            !Array.isArray(order.responses) ||
            order.responses.some(n=>n!==null && (!Number.isSafeInteger(n)||n<0)))
            throw Error('Each order requires paid:boolean, need:positive integer, responses: array of nonnegative integers or null');
    }
    return input;
}
try {
    const args=process.argv.slice(2);
    if(args.length!==0 && (args.length!==2 || args[0]!=='--max-steps' || !/^\d+$/.test(args[1])))
        throw Error('Usage: node cli.mjs [--max-steps N] < input.json');
    const raw=readFileSync(0,'utf8');
    if(raw.length>1_000_000) throw Error('Input exceeds 1 million characters');
    const input=JSON.parse(raw);
    // Consume whole JSON strings first, then inspect unquoted number lexemes.
    // JSON.parse normalizes 1.0 and 1e0 to 1; the Python model distinguishes
    // these from integer literals, so reject them before runtime validation.
    const tokens=/"(?:[^"\\]|\\[\s\S])*"|(-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)/g;
    for(const [,number] of raw.matchAll(tokens)){
        if(number!==undefined&&(/[.eE]/.test(number)||!Number.isSafeInteger(Number(number))))
            throw Error('JSON requires safe integer literals, not decimals or exponent notation');
    }
    const result=run(validateInput(input),args.length?Number(args[1]):500);
    process.stdout.write(JSON.stringify(result)+'\n');
    process.exitCode=result.status==='ok'?0:3;
} catch(error) {
    process.stdout.write(JSON.stringify({status:'error',message:error.message})+'\n');
    process.exitCode=2;
}
