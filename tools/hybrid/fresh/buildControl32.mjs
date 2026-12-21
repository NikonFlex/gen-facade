import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';
import {profiles21} from './synth/styles21.mjs';
import {catalog,freePool,hash} from './pool32.mjs';
import {prepare} from './control32.mjs';

const [source,dir]=process.argv.slice(2);
if(!dir)throw Error('node buildControl32.mjs SITE31 OUT');
const site=dir+'/site/';
mkdirSync(site,{recursive:true});
const save=(name,data)=>writeFileSync(site+name+'.json',JSON.stringify(data)+'\n');
save('catalog',catalog(source));
const commands=[1,2,3,'axis'],keys=['grouped','contrast','axis','groupAxis'];
const all=[],projects=[];
for(const {id:style,label} of profiles21){
 const pool=freePool(source,style);
 const data=JSON.parse(readFileSync(dir+'/parts/'+style+'.json'));
 assert.deepEqual(data.map(x=>x.id),pool.map(x=>x.id));
 const homes=[];
 for(const [i,{id,project}] of pool.entries()){
  const row=data[i];
  assert.equal(row.style,style);
  assert.deepEqual(row.results.map(r=>r.k),commands);
  homes.push({id,project:{...project,input:prepare(project.input)}});
  for(const result of row.results)all.push({style,id,before:row.before,...result});
 }
 projects.push({style,label,ids:homes.map(r=>r.id)});
 save('style-'+style,homes);
}
assert.equal(all.length,1778*4);
function median(xs){
 xs.sort((a,b)=>a-b);
 const m=xs.length/2;
 return m?(xs[Math.floor(m)]+xs[Math.ceil(m)-1])/2:null;
}
function counts(rows){
 const n=status=>rows.filter(r=>r.status===status).length;
 const na=n('na'),already=n('already'),moved=n('moved'),conflict=n('conflict'),rejected=n('rejected');
 assert.equal(na+already+moved+conflict+rejected,rows.length);
 return {na,already,moved,conflict,rejected};
}
function effects(rows,key){
 const pairs=rows.filter(r=>r.status!=='na'&&[r.before[key],r.after[key]].every(Number.isFinite));
 const mean=field=>pairs.length?pairs.reduce((s,r)=>s+r[field][key],0)/pairs.length:null;
 const up=pairs.filter(r=>r.after[key]>r.before[key]+1e-9).length;
 const down=pairs.filter(r=>r.after[key]<r.before[key]-1e-9).length;
 return {n:pairs.length,before:mean('before'),after:mean('after'),up,down};
}
const examples=[];
function summary(k){
 const rows=all.filter(r=>r.k===k),changes=rows.filter(r=>r.status==='moved');
 for(const status of ['moved','conflict','rejected']){
  const first=rows.find(r=>r.status===status);
  if(first)examples.push(first);
 }
 const reasons={};
 for(const r of rows)if(r.reason)reasons[r.reason]=(reasons[r.reason]??0)+1;
 const transition=field=>{
  const measure=fn=>changes.filter(r=>fn(r[field])).length;
  return {failed:measure(d=>!d||d.error),details:measure(d=>d?.details),cuts:measure(d=>d?.cuts),
   same:measure(d=>d&&!d.error&&!d.details&&!d.cuts)};
 };
 return {k,...counts(rows),reasons,median:median(changes.map(r=>r.shift)),max:changes.length?Math.max(...changes.map(r=>r.shift)):null,
  decor:transition('decor'),lock:transition('lock'),move:transition('move'),
  effects:Object.fromEntries(keys.map(key=>[key,effects(rows,key)])),
  profiles:projects.map(({style})=>({style,...counts(rows.filter(r=>r.style===style))}))};
}
const summaryRows=commands.map(summary);
save('report',{hash:hash(all),summary:summaryRows});
save('index',{projects,examples,summary:summaryRows.map(({profiles,...r})=>r)});
const csv=[['style','id','command','wall','floor','start','upper','status','reason','shift_m','moved',
 'decor_error','details_changed','cuts_changed','lock_details','lock_cuts','move_details','move_cuts','layout_sha256',...keys.flatMap(k=>[k+'_before',k+'_after'])]];
for(const r of all){
 const {style,id,k,q,status,reason,shift,count,decor}=r;
 csv.push([style,id,k,q?.wall,q?.floor,q?.start,q?.upper,status,reason,shift,count,
  decor?.error,decor?.details,decor?.cuts,r.lock?.details,r.lock?.cuts,r.move?.details,r.move?.cuts,r.hash,...keys.flatMap(key=>[r.before[key],r.after[key]])]);
}
const escape=v=>typeof v==='string'?'"'+v.replaceAll('"','""')+'"':v;
writeFileSync(site+'requests.csv',csv.map(r=>r.map(escape).join(',')).join('\n')+'\n');
copyFileSync(new URL('control32.html',import.meta.url),site+'index.html');
