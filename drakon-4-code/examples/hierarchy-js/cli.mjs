import {readFileSync} from 'node:fs';
import {run} from './generated/machines.mjs';
try{
    const max=process.argv.length===3?Number(process.argv[2]):1000;
    if(process.argv.length>3)throw Error('Usage: node cli.mjs [max-steps] < input.json');
    const result=run(JSON.parse(readFileSync(0,'utf8')),max);
    console.log(JSON.stringify(result));
    process.exitCode={ok:0,counterexample:1,error:2,incomplete:3}[result.status];
}catch(e){console.log(JSON.stringify({status:'error',message:String(e.message)}));process.exitCode=2;}
