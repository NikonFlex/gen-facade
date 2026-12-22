import assert from 'node:assert/strict';
import {readFileSync,readdirSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {root,signals} from './render.mjs';

const read=p=>JSON.parse(readFileSync(root+p));
const methods=['net','template','local'];
const eps=1e-5;
const count=(rows,p)=>rows.filter(p).length;
const round=n=>+n.toFixed(7);

export function restore(before,pairs){
 assert.equal(pairs.length,before.length);
 return before.map((o,i)=>{
  if(o.kind!=='window'){
   assert.equal(pairs[i],null);
   return o;
  }
  const [a,b]=pairs[i];
  assert.ok(Number.isFinite(a)&&Number.isFinite(b)&&a<b);
  return {...o,u:(a+b)/200,width:(b-a)/100};
 });
}

function travel(xs,ys){
 return round(Math.max(...xs.map((o,i)=>100*Math.abs(o.u-ys[i].u)+50*Math.abs(o.width-ys[i].width))));
}

export function metric(rows,method,field,threshold=0){
 let tp=0,tn=0,fp=0,fn=0,sum=0;
 const flag=v=>threshold?v>=threshold-1e-6:v>0;
 for(const r of rows){
  const y=r.truth[field],p=r[method][field];
  assert.equal(y===null,p===null);
  if(y===null)continue;
  assert.ok(Number.isFinite(p)&&Number.isFinite(y));
  sum+=Math.abs(p-y);
  if(flag(y)){if(flag(p))tp++;else fn++}
  else if(flag(p))fp++;else tn++;
 }
 const n=tp+tn+fp+fn;
 return {tp,fp,fn,tn,n,mae:n?round(sum/n):null,f1:tp+fp+fn?round(2*tp/(2*tp+fp+fn)):null};
}

function evaluate(doc,s,index,pred){
 const row=s.rows[index];
 assert.deepEqual(pred.key,[doc.id,s.w,index]);
 const truth=signals(s.before,row.after,s.wall,s.config);
 assert.deepEqual(truth,row.truth);
 const r={key:pred.key,name:row.name,truth,travel:travel(s.before,row.after)};
 for(const method of methods){
  const ys=restore(s.before,pred[method]);
  const error=travel(row.after,ys);
  r[method]={...signals(s.before,ys,s.wall,s.config),error,exact:error<eps};
 }
 return r;
}

function stats(rows){
 const far=rows.filter(r=>r.travel>30+eps);
 const scores=Object.fromEntries(methods.map(m=>[m,{
  exact:count(rows,r=>r[m].exact),farExact:count(far,r=>r[m].exact),
  vertical:metric(rows,m,'vertical'),vertical5:metric(rows,m,'vertical',5),
  mirror:metric(rows,m,'mirror'),mirror5:metric(rows,m,'mirror',5),
 }]));
 return {n:rows.length,far:far.length,scores};
}

function controls(rows){
 const out={};
 for(const [a,b] of [['one10','axis10'],['row','wall'],['axis10','balanced'],['width10','one10']]){
  const links=rows.filter(r=>r.truth.links.length);
  const hits=new Map(links.filter(r=>r.name===b).map(r=>[r.key.slice(0,2).join(),r]));
  const first=links.filter(r=>r.name===a&&hits.has(r.key.slice(0,2).join()));
  const second=first.map(r=>hits.get(r.key.slice(0,2).join()));
  const tally=xs=>({vertical:count(xs,r=>r.truth.vertical>0),mirror:count(xs,r=>r.truth.mirror>0),
   neither:count(xs,r=>!r.truth.vertical&&!r.truth.mirror),other:count(xs,r=>r.truth.other.length)});
  out[a+'-'+b]={pairs:first.length,houses:new Set(first.map(r=>r.key[0])).size,[a]:tally(first),[b]:tally(second)};
 }
 return out;
}

function report(split){
 const preds=read(split+'-predictions.json'),rows=[],skips={},houses=new Set(),walls=new Set();
 const files=readdirSync(root+split).filter(f=>f.endsWith('.json')).sort();
 assert.equal(files.length,split==='hold'?48:49);
 for(const file of files){
  const doc=read(split+'/'+file);
  for(const s of doc.samples)for(const [i,row] of s.rows.entries()){
   if(row.skip){skips[row.skip]=(skips[row.skip]??0)+1;continue}
   rows.push(evaluate(doc,s,i,preds[rows.length]));
   houses.add(doc.id);walls.add(doc.id+'/'+s.w);
  }
 }
 assert.equal(rows.length,preds.length);
 const summary={houses:houses.size,walls:walls.size,skips,...stats(rows)};
 if(split==='hold')summary.controls=controls(rows);
 writeFileSync(root+split+'-cases.json',JSON.stringify(rows));
 return summary;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const results={hold:report('hold'),replay:report('replay')};
 writeFileSync(root+'results.json',JSON.stringify(results,null,2));
}
