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
    const result=run(validateInput(JSON.parse(raw)),args.length?Number(args[1]):500);
    process.stdout.write(JSON.stringify(result)+'\n');
    process.exitCode=result.status==='ok'?0:3;
} catch(error) {
    process.stdout.write(JSON.stringify({status:'error',message:error.message})+'\n');
    process.exitCode=2;
}
