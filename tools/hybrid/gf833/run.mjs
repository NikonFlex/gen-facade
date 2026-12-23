import {root,panel,learning,load,read,save,each,masked,labels,propose32,prior,measure,projectFor} from './data.mjs';
import {location} from './location.mjs';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const {generate}=await import('../fresh/synth/core.mjs');
const {lib}=await import('../gf88/scan.mjs');
const {diagnose}=await import('../gf826/details.mjs');
const {TARGET_REASON}=await import('../gf823/details.mjs');
const build=p=>generate(lib,structuredClone(p.input));
export const strip=row=>Object.fromEntries(Object.entries(row).filter(([k])=>!labels.includes(k)));
const networks=['old','control','net'];
const dir=key=>root+(key==='net'?'':key+'/');

// Describe the positions seen during the rejected attempts. Never render a proposed repair here.
function envelope(parts,d,added){
 const xy=parts.filter(p=>p.wall===d.wall-1&&p.id===d.code&&
  (p.opening??null)===(d.opening===null?null:d.opening-1)).flatMap(p=>p.points);
 assert(xy.length);
 const xs=xy.map(p=>p[0]),ys=xy.map(p=>p[1]);
 return {wall:d.wall-1,added,left:Math.min(...xs),right:Math.max(...xs),bottom:Math.min(...ys),top:Math.max(...ys)};
}
function history(item,h,first){
 const attempts=[],boxes=[];
 assert(first.indices.length<=2);
 for(const i of first.indices){
  const r=first.rows[i],row=strip(r),reason=r.reason;
  assert(!r.ok&&reason);
  let detail={};
  if(reason===TARGET_REASON||reason.split('; ').includes('геометрия')){
   const after=build(projectFor(item.project,row));
   detail=diagnose(h,after,reason);
   for(const d of detail.added??[])boxes.push(envelope(after.decor.parts,d,true));
   for(const d of detail.lost??[])boxes.push(envelope(h.decor.parts,d,false));
  }
  attempts.push({row,detail,reason});
 }
 return {attempts,boxes};
}

// All first-stage expansions keep the original centre. Measure motion relative to that axis.
export function direction(h,row,boxes){
 let close=0,open=0,free=0,tight=0;
 for(const p of boxes){
  let nearest=Infinity,motion=0;
  row.changes.forEach(([w,i],k)=>{
   if(w!==p.wall)return;
   const o=h.walls[w].openings[i];
   if(o.t<=p.bottom||o.b>=p.top)return;
   const dx=(p.left+p.right)/2-o.u;
   const gap=Math.max(p.left-o.u,o.u-p.right)-(o.width+.1)/2;
   if(gap>2||gap>=nearest)return;
   nearest=gap;
   motion=(row.shifts?.[k]??0)*Math.sign(dx);
  });
  if(p.added){close+=Math.max(0,motion);open+=Math.max(0,-motion);}
  else{free+=Math.max(0,-motion);tight+=Math.max(0,motion);}
 }
 return {loc_close_added:close,loc_open_added:open,loc_free_lost:free,loc_tight_lost:tight};
}

export function attach(item,first,doc){
 assert.equal(item.key,doc.key);
 assert.equal(item.id,doc.id);
 assert.equal(item.key,first.key);
 assert.equal(item.id,first.id);
 if(!doc.rows.length)return doc;
 const h=build(item.project);
 const {attempts,boxes}=history(item,h,first);
 return {...doc,rows:doc.rows.map(record=>{
  const row=strip(record);
  const added={...location(h,row,attempts),...direction(h,row,boxes)};
  assert(Object.entries(added).every(([k,v])=>k.startsWith('loc_')&&Number.isFinite(v)&&!(k in row.features)));
  return {...record,features:{...row.features,...added}};
 })};
}
export function makeMenu(item,first){
 const doc=attach(item,first,propose32(item,first));
 return {...doc,rows:doc.rows.map(row=>masked(row,'net'))};
}

function train(entry){
 const doc=read(entry.file),item=load(entry);
 const first=read(entry.old);
 // Only a prefix of the historical first stage is visible to the location encoder.
 const clean=first.rows.map(strip);
 const indices=prior(clean,first.rows);
 const data=attach(item,{...first,indices},doc);
 const control=data.rows.map(r=>({...r,features:masked(strip(r),'control').features}));
 save(root+'train/'+item.id+'.json',data);
 save(root+'control/train/'+item.id+'.json',{...data,rows:control});
 return {rows:data.rows.length};
}

export function orders(rows,scores){
 const rule=rows.map((_,i)=>i).sort((a,b)=>rows[b].rule-rows[a].rule||a-b);
 const out={rule};
 for(const k of networks){
  const probs=scores[k];
  assert(probs.length===rows.length&&probs.every(s=>Number.isFinite(s.ok)&&s.ok>=0&&s.ok<=1));
  out[k]=rule.slice().sort((i,j)=>probs[j].ok-probs[i].ok);
 }
 return out;
}
export function scores(){
 const all=networks.map(k=>[k,read(dir(k)+'scores.json')]);
 return id=>Object.fromEntries(all.map(([k,d])=>[k,d[id]]));
}
async function main(){
 const step=process.argv[2],path=root+'order.json';
 if(step!=='test')assert(!existsSync(path)&&!existsSync(root+'test'));
 if(step==='train')return each(learning(),train);
 if(step==='menu')return each(panel(),item=>{
  const doc=makeMenu(item,read(root+'first/'+item.id+'.json'));
  for(const key of networks)save(dir(key)+'menu/'+item.id+'.json',{...doc,rows:doc.rows.map(r=>masked(r,key))});
  return {rows:doc.rows.length};
 });
 const byId=scores(),get=id=>read(root+'menu/'+id+'.json');
 if(step==='order')return save(path,Object.fromEntries(panel().map(({id})=>[id,orders(get(id).rows,byId(id))])));
 assert.equal(step,'test');
 const frozen=read(path);
 await each(panel(),item=>{
  const doc=get(item.id);
  assert.deepEqual(orders(doc.rows,byId(item.id)),frozen[item.id]);
  save(root+'test/'+item.id+'.json',measure(item,doc));
  return {rows:doc.rows.length};
 });
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await main();
