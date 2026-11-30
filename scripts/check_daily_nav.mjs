import {parseNav} from '../nav-worker/src/index.mjs';
import assert from 'node:assert/strict';
import {setTimeout as sleep} from 'node:timers/promises';
export function expectedDate(now, holidays=[]){
 const d=new Date(now.getTime()+19800000);
 d.setUTCDate(d.getUTCDate()-1);
 while([0,6].includes(d.getUTCDay())||holidays.includes(d.toISOString().slice(0,10))) d.setUTCDate(d.getUTCDate()-1);
 return d.toISOString().slice(0,10);
}
export function validate(raw,target){
 const rows=parseNav(raw);
 const fresh=rows.filter(r=>new Date(r.date+' UTC').toISOString().slice(0,10)>=target).length;
 return {total:rows.length,fresh,ready:rows.length>=1000&&fresh>=rows.length*0.9};
}
if(process.argv.includes('--test')){
 assert.equal(expectedDate(new Date('2026-11-30T18:30:00Z')),'2026-11-30');
 assert.equal(expectedDate(new Date('2026-11-29T18:30:00Z')),'2026-11-27');
 assert.equal(expectedDate(new Date('2026-11-30T18:30:00Z'),['2026-11-30']),'2026-11-27');
 const raw=Array.from({length:1000},(_,i)=>`${100000+i};-;-;Fund;10;27-Nov-2025`).join('\n');
 assert.equal(validate(raw,'2025-11-27').ready,true);
 assert.equal(validate(raw,'2025-11-28').ready,false);
 assert.equal(validate('invalid','2025-11-27').ready,false);
 console.log('Tests passed');
}else{
 const holidays=JSON.parse(process.env.NAV_HOLIDAYS||'[]');
 const target=expectedDate(new Date(),holidays);
 if(process.env.AMFI_ACCESS_APPROVED!=='true'){
 console.log('Live retrieval disabled pending authorization'); 
 }else{
 const maxAttempts=process.env.GITHUB_EVENT_NAME==='workflow_dispatch'?1:5;
 for(let i=1;i<=maxAttempts;i++){
 try{
 const r=await fetch('https://portal.amfiindia.com/spages/NAVAll.txt',{redirect:'error',signal:AbortSignal.timeout(30000),cache:'no-store'});
 if(!r.ok)throw Error('HTTP '+r.status);
 const status=validate(await r.text(),target);
 console.log(JSON.stringify({attempt:i,target,...status}));
 if(status.ready)break;
 }catch(e){console.log('Attempt '+i+' failed: '+e.message);}
 if(i===maxAttempts){process.exitCode=1;break;}
 await sleep(900000);
 }
 }
}
