import {parseNav} from '../nav-worker/src/index.mjs';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
export function expectedDate(now, holidays=[]){
 const d=new Date(now.getTime()+19800000);
 d.setUTCDate(d.getUTCDate()-1);
 while([0,6].includes(d.getUTCDay())||holidays.includes(d.toISOString().slice(0,10))) d.setUTCDate(d.getUTCDate()-1);
 return d.toISOString().slice(0,10);
}
export function validate(raw,target,required=[]){
 const rows=parseNav(raw);
 const fresh=rows.filter(r=>new Date(r.date+' UTC').toISOString().slice(0,10)>=target).length;
 const current=new Set(rows.filter(r=>new Date(r.date+' UTC').toISOString().slice(0,10)>=target).map(r=>r.schemeCode));
 const missing=required.filter(code=>!current.has(code));
 const valid=rows.length>=1000;
 return {total:rows.length,fresh,older:rows.length-fresh,valid,requiredCount:required.length,missingCount:missing.length,ready:valid&&(required.length?missing.length===0:fresh>0)};
}
const iso=r=>new Date(r.date+' UTC').toISOString().slice(0,10);
export function merge(previous,incoming){
 const map=new Map(previous.map(r=>[r.schemeCode,r]));
 for(const r of incoming){const old=map.get(r.schemeCode);if(!old||iso(r)>=iso(old))map.set(r.schemeCode,r);}
 return [...map.values()].sort((a,b)=>a.schemeCode.localeCompare(b.schemeCode));
}
if(process.argv.includes('--test')){
 assert.equal(merge([{schemeCode:'1',date:'28-Nov-2025',nav:'11'}],[{schemeCode:'1',date:'27-Nov-2025',nav:'10'}])[0].nav,'11');
 assert.equal(expectedDate(new Date('2026-11-30T18:30:00Z')),'2026-11-30');
 assert.equal(expectedDate(new Date('2026-11-29T18:30:00Z')),'2026-11-27');
 assert.equal(expectedDate(new Date('2026-11-30T18:30:00Z'),['2026-11-30']),'2026-11-27');
 const raw=Array.from({length:1000},(_,i)=>`${100000+i};-;-;Fund;10;27-Nov-2025`).join('\n');
 assert.equal(validate(raw,'2025-11-27').ready,true);
 assert.equal(validate(raw,'2025-11-28').ready,false);
 const mixed=raw+'\n1009999;-;-;Older;10;26-Nov-2025';
 assert.equal(validate(mixed,'2025-11-27').ready,true);
 assert.equal(validate(mixed,'2025-11-27',['1009999']).ready,false);
 assert.equal(validate(mixed,'2025-11-27',['100000']).ready,true);
 assert.equal(validate('invalid','2025-11-27').ready,false);
 console.log('Tests passed');
}else{
 const holidays=JSON.parse(process.env.NAV_HOLIDAYS||'[]');
 const target=expectedDate(new Date(),holidays);
 if(process.env.AMFI_ACCESS_APPROVED!=='true'){
 console.log('Live retrieval disabled pending authorization'); 
 }else{
 const maxAttempts=1;
 for(let i=1;i<=maxAttempts;i++){
 try{
 const r=await fetch('https://portal.amfiindia.com/spages/NAVAll.txt',{redirect:'error',signal:AbortSignal.timeout(30000),cache:'no-store'});
 if(!r.ok)throw Error('HTTP '+r.status);
 const required=(process.env.NAV_REQUIRED_CODES||'').split(',').map(x=>x.trim()).filter(Boolean);
 const raw=await r.text();
 const status=validate(raw,target,required);
 console.log(JSON.stringify({attempt:i,target,...status}));
 if(status.ready){
 const dir='data/nav';
 await mkdir(dir,{recursive:true});
 let previous=[];
 try{previous=JSON.parse(await readFile(dir+'/latest.json','utf8')).data;}catch(e){if(e.code!=='ENOENT')throw e;}
 const data=merge(previous,parseNav(raw));
 const fetchedAt=new Date().toISOString();
 await writeFile(dir+'/latest.json',JSON.stringify({schema:1,source:'AMFI',fetchedAt,data})+'\n');
 await writeFile(dir+'/status.json',JSON.stringify({schema:1,source:'AMFI',fetchedAt,target,...status,stored:data.length})+'\n');
 break;
 }
 }catch(e){console.log('Attempt '+i+' failed: '+e.message);}
 if(i===maxAttempts){process.exitCode=1;break;}
 }
 }
}
