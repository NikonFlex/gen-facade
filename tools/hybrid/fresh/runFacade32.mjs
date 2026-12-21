import assert from 'node:assert/strict';
import {mkdirSync,writeFileSync} from 'node:fs';
import {generate} from './synth/core.mjs';
import {check31} from './synth/check31.mjs';
import {catalog,freePool,hash} from './pool32.mjs';
import {control,prepare,rowsOf,openings} from './control32.mjs';
import {facade,measureWall,preserved} from './facade32.mjs';

const [site,out,start='1',end='24']=process.argv.slice(2);
if(!out)throw Error('node runFacade32.mjs SITE31 OUT [FIRST LAST]');
const lib=catalog(site);
function measure(before,{h,status,count=0,shift=0,reason,required}){
 const after=measureWall(h,0),keep=preserved(before,after);
 const {matched,total,mirrorError}=after;
 return {status,reason,count,shift,required,matched,mirrorError,keep,
  full:after.windows>0&&keep&&matched===total&&mirrorError<=.01+1e-8,hash:hash(openings(h))};
}
function study(row,style){
 const input=prepare(row.project.input),h=generate(lib,input);
 assert.equal(check31(h).signature,row.signature);
 const before=measureWall(h,0),rows=rowsOf(h).filter(r=>r.wall===0);
 const [a=[],b=[]]=rows.map(r=>r.boxes);
 const left=a.filter(o=>o.axis<before.centre).length;
 const original={h,status:'base'};
 let single={h,status:'na'};
 if(before.total){
  const gap=i=>Math.abs(a[0].axis-b[i].axis);
  const upper=b.reduce((best,_,i)=>gap(i)<gap(best)?i:best,0);
  single=control(lib,input,h,{wall:0,k:'axis',floor:0,start:0,upper});
 }
 const run=mirror=>facade(lib,input,h,{wall:0,mirror,limit:.5});
 return {style,id:row.id,lower:a.length,upper:b.length,left,total:before.total,
  base:measure(before,original),single:measure(before,single),
  axes:measure(before,run(false)),wall:measure(before,run(true))};
}
mkdirSync(out,{recursive:true});
for(let i=Number(start);i<=Number(end);i++){
 const data=freePool(site,i).map(r=>study(r,i));
 writeFileSync(out+'/'+i+'.json',JSON.stringify(data)+'\n');
 console.log(i,data.length);
}
