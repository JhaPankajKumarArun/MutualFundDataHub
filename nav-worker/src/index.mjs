export function parseNav(text){
 const rows=new Map();
 for(const line of text.split(/\r?\n/)){
 const c=line.split(';').map(s=>s.trim());if(![6,8].includes(c.length)||!/^\d+$/.test(c[0]))continue;
 const nav=Number(c.at(-2)),m=/^(\d{1,2})-([A-Za-z]{3})-(\d{4})$/.exec(c.at(-1));if(!m||!Number.isFinite(nav)||nav<=0)continue;
 const month=['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'].indexOf(m[2].toLowerCase())+1;if(!month)continue;
 const iso=m[3]+'-'+String(month).padStart(2,'0')+'-'+m[1].padStart(2,'0');const d=new Date(iso+'T00:00:00Z');if(!Number.isFinite(+d)||d.toISOString().slice(0,10)!==iso||iso>new Date(Date.now()+19800000).toISOString().slice(0,10))continue;
 const row={schemeCode:c[0],isinGrowth:c[1]==='-'?null:c[1],isinDivReinvestment:c[2]==='-'?null:c[2],schemeName:c.slice(3,-2).filter(Boolean).join(' - '),nav:String(nav),date:c.at(-1),iso};
 const old=rows.get(c[0]);if(!old||old.iso<iso)rows.set(c[0],row);else if(old.iso===iso&&old.nav!==row.nav)throw Error('Conflicting NAV for '+c[0]);
 }return [...rows.values()].map(({iso,...r})=>r);
}
let cached=null,pending=null;
export default {async fetch(request,env){
 const origin=request.headers.get('Origin'),allowed=env.ALLOWED_ORIGIN||'https://jhapankajkumararun.github.io',headers={'Content-Type':'application/json','Cache-Control':'no-store','Vary':'Origin',...(origin===allowed?{'Access-Control-Allow-Origin':allowed,'Access-Control-Allow-Headers':'Authorization','Access-Control-Allow-Methods':'GET, OPTIONS'}:{})};
 const reply=(body,status=200)=>new Response(JSON.stringify(body),{status,headers});
 if(origin&&origin!==allowed)return reply({error:'Origin denied'},403);
 if(request.method==='OPTIONS')return new Response(null,{status:204,headers});
 if(request.method!=='GET'||new URL(request.url).pathname!=='/nav/latest')return reply({error:'Not found'},404);
 if(env.AMFI_ACCESS_APPROVED!=='true'||!env.NAV_TOKEN)return reply({error:'Service disabled pending authorized data access'},503);
 if(request.headers.get('Authorization')!=='Bearer '+env.NAV_TOKEN)return reply({error:'Unauthorized'},401);
 try{if(!cached||Date.now()-cached.time>300000){
 pending ||= (async()=>{const r=await fetch('https://portal.amfiindia.com/spages/NAVAll.txt',{signal:AbortSignal.timeout(20000)});if(!r.ok)throw Error('AMFI HTTP '+r.status);const rows=parseNav(await r.text());if(rows.length<100)throw Error('Invalid feed');cached={time:Date.now(),rows};})().finally(()=>{pending=null});await pending;}
 return reply({source:'AMFI',fetchedAt:new Date(cached.time).toISOString(),data:cached.rows});
 }catch(e){return reply({error:'AMFI retrieval failed'},502)}
}};
