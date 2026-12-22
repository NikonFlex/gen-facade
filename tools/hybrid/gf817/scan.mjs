import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {findRoom,roundMeters as round} from '../gf5/geometry.mjs';
import {save} from '../gf82/run.mjs';
import {preview,read} from '../gf88/scan.mjs';
import {coordinates} from '../gf89/detail.mjs';
import {screen} from '../gf810/menu.mjs';
import {otherRooms} from '../gf811/menu.mjs';
import {prepare} from '../gf815/scan.mjs';
import {envelopes,hints,margin} from '../gf816/menu.mjs';
import {optimum} from '../gf816/limits.mjs';
import {homes,root} from './control.mjs';
import {solveRow} from './rows.mjs';

const eps=1e-7;
const grid=x=>Math.floor(20*x+eps)/20;
const win=o=>o.kind==='window';
const key=p=>JSON.stringify(coordinates(p));

export function proposals(item,h,prior){
 const {project:base,widths}=item;
 const {level,floors,rooms,fixed}=base.input;
 const env=envelopes(h),seen=new Set(prior.map(a=>JSON.stringify(a.x.coords)));
 seen.add(key(base));
 const offers=[],blocked={};
 function skip(rule){blocked[rule]=(blocked[rule]??0)+1}
 const live=fixed.map((row,i)=>row.flatMap((o,j)=>
  win(o)&&findRoom(rooms,level,i,o).use==='living'?[j]:[]));
 const linked=fixed.map((row,i)=>row.flatMap((o,j)=>win(o)&&live[i].length?[j]:[]));
 const single=live.flatMap((ids,i)=>ids.length?[live.map((a,k)=>i===k?a:[])]:[]);
 const patterns=new Map([live,linked,...single].map(ids=>[JSON.stringify(ids),ids]));
 // Independent lift per wall, common change in format to stay within three types.
 // A fixed-size translation works even when no more glass can be added.
 const cache=new Map();
 function plans(i,ids,dw,dh,safe){
  const k=[i,ids.join('.'),dw,dh,safe].join('/');
  if(cache.has(k))return cache.get(k);
  const row=fixed[i];
  const cap=grid(Math.min(.30,...ids.map(j=>{
   const o=row[j],top=Math.max(h.r.lintel,safe?env[i][j].top+.18:0);
   return (1+Math.floor(o.b/level))*level-o.t-top;
  })));
  const lift=round(cap-dh);
  if(cap<0||lift<0||lift>.5||margin(row,ids,widths[i]*floors*level*.50,dw,cap)>lift+eps){
   skip('остекление или высота');return [];
  }
  const sized=row.map((o,j)=>!ids.includes(j)?o:{...o,width:round(o.width+dw),b:round(o.b+lift),t:round(o.t+cap)});
  const values=solveRow(h,h.walls[i],env[i],sized);
  if(!values.length)skip('нет ряда в пределах поиска по осям и композиции');
  cache.set(k,values);
  return values;
 }
 for(const ids of patterns.values()){
  const active=ids.flatMap((a,i)=>a.length?[i]:[]);
  for(let width=0;width<=10;width++)for(const dh of [0,.05,.10,.15,.20,.25,.30,-.05,-.10,-.20]){
   const dw=width/20;
   for(const safe of [false,true]){
    const rows=[];
    for(const i of active){
     rows[i]=plans(i,ids[i],dw,dh,safe);
     if(!rows[i].length)break;
    }
    if(!active.every(i=>rows[i]?.length))continue;
    for(let j=0;j<Math.max(...active.map(i=>rows[i].length));j++){
     const next=fixed.map((xs,i)=>rows[i]?.[j]??rows[i]?.[0]??xs);
     const p={...base,input:{...base.input,fixed:next},yard:{...base.yard,garden:'3'}};
     const signature=key(p);
     if(seen.has(signature))continue;
     seen.add(signature);
     const issues=screen(h,p);
     if(issues.length){skip(issues[0].rule);continue}
     const cap=Math.max(...active.map(i=>next[i][ids[i][0]].t-fixed[i][ids[i][0]].t));
     const x={...preview(base,p,widths,2000),dw:width*5,up:round(100*cap),
      down:round(100*(dh-cap)),coords:coordinates(p)};
     if(Math.min(x.edge,x.clear,x.aspect)<-eps||x.gap<h.r.pier-eps){skip('зазоры или пропорции');continue}
     const outside=otherRooms(base,p);
     offers.push({project:p,x,hint:hints(h,env,p),outside,
      modes:outside.length?['linked']:['linked','living'],issues:[]});
    }
   }
  }
 }
 // Alternate protected envelopes, widening, shifting, and single-wall edits.
 const options=[];
 const distinct=new Set();
 for(let i=0;i<12&&offers.length;i++){
  function utility({x,hint:[top,side,n,count,,area],outside}){
   const gain=area+.70*x.up+.35*x.projected;
   const risk=35*Math.max(0,.35-top)+35*Math.max(0,.25-side)+3*outside.length;
   const base=gain-risk-.15*x.delta-.03*n;
   const bonus=[0,x.shift>.049?35:0,!x.dw?35:0,0][i%4];
   const signature=[x.dw,x.up,x.down,count].join('/');
   return base+bonus-(distinct.has(signature)?18:0)-(i%4===3?4*count:0);
  }
  offers.sort((a,b)=>utility(b)-utility(a));
  const opt=offers.shift(),{x,hint}=opt;
  distinct.add([x.dw,x.up,x.down,hint[3]].join('/'));
  options.push({...opt,code:2000+i});
 }
 return {options,blocked,remaining:offers.length};
}

export function extend(item,prior){
 assert.equal(item.id,prior.id,'control mismatch');
 assert.equal(item.key,prior.key);
 const {base,before,check}=prepare(item);
 assert.deepEqual(base,prior.base);
 const {options,blocked,remaining}=proposals(item,before,prior.actions);
 const extra=options.map(({project,...meta})=>({...meta,result:check({project})}));
 return {...prior,priorCount:prior.actions.length,rowBlocks:blocked,unselected:remaining,actions:prior.actions.concat(extra)};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [mode,part=0,total=1]=process.argv.slice(2);
 const path=mode==='test'?root+'prior/':'outputs/gf816/test/';
 mkdirSync(root+mode,{recursive:true});
 for(const [i,item] of homes(mode).entries()){
  if(i%+total!==+part)continue;
  const control=read(path+item.id+'.json');
  const resolved=mode==='diagnosis'&&optimum(control,15,control.actions.length).s===100;
  const d=resolved?{...control,priorCount:control.actions.length,skipped:true}:extend(item,control);
  save(root+mode+'/'+d.id+'.json',d);
  console.log(d.id,d.actions.length-d.priorCount);
 }
}
