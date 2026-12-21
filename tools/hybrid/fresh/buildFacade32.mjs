import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {freePool,hash} from './pool32.mjs';

const [source,dir,site]=process.argv.slice(2);
if(!site)throw Error('node buildFacade32.mjs SITE31 OUT SITE');
mkdirSync(site,{recursive:true});
const all=[];
for(let style=1;style<=24;style++){
 const rows=JSON.parse(readFileSync(dir+'/parts/'+style+'.json'));
 assert.deepEqual(rows.map(r=>[r.style,r.id]),freePool(source,style).map(r=>[style,r.id]));
 all.push(...rows);
}
assert.equal(all.length,1778);
const modes=['base','single','axes','wall'];
function median(values){
 if(!values.length)return null;
 const n=values.length>>1;
 values.sort((a,b)=>a-b);
 return (values[n]+values[values.length-1-n])/2;
}
const count=(rows,predicate)=>rows.filter(predicate).length;
function summary(rows,mode){
 const variants=rows.map(r=>r[mode]),moved=variants.filter(v=>v.status==='moved');
 const observed=variants.filter(v=>Number.isFinite(v.mirrorError));
 const histogram=values=>Object.fromEntries(Object.entries(Object.groupBy(values,v=>v)).map(([k,a])=>[k,a.length]));
 return {status:histogram(variants.map(v=>v.status)),
  reasons:histogram(variants.filter(v=>v.reason&&v.status!=='limit').map(v=>v.reason)),
  matched:variants.reduce((a,v)=>a+v.matched,0),
  covered:count(rows,r=>r.total>0&&r[mode].matched===r.total),
  full:count(variants,v=>v.full),lost:count(variants,v=>!v.keep),
  gain:count(rows,r=>!r.base.full&&r[mode].full),loss:count(rows,r=>r.base.full&&!r[mode].full),
  mirrorMean:observed.length?observed.reduce((a,v)=>a+v.mirrorError,0)/observed.length:null,
  medianShift:median(moved.map(v=>v.shift)),maximum:moved.length?Math.max(...moved.map(v=>v.shift)):null};
}
function cohort(rows){
 return {n:rows.length,total:rows.reduce((s,r)=>s+r.total,0),
  odd:count(rows,r=>r.lower%2),asymmetric:count(rows,r=>2*r.left!==r.lower),
  ...Object.fromEntries(modes.map(m=>[m,summary(rows,m)]))};
}
const report={hash:hash(all),all:cohort(all),both:cohort(all.filter(r=>r.total)),
 multi:cohort(all.filter(r=>r.total>=2)),other:cohort(all.filter(r=>!r.total))};
writeFileSync(site+'/facade.json',JSON.stringify(report,null,2)+'\n');
const csv=[['style','id','lower','upper','left','total','mode',...Object.keys(all[0].base),'reason','required']];
for(const {style,id,lower,upper,left,total,...data} of all)for(const mode of modes){
 const v=data[mode];
 csv.push([style,id,lower,upper,left,total,mode,...Object.keys(all[0].base).map(k=>v[k]),v.reason,v.required]);
}
const value=x=>typeof x==='string'?'"'+x.replaceAll('"','""')+'"':x;
writeFileSync(site+'/facade.csv',csv.map(r=>r.map(value).join(',')).join('\n')+'\n');
