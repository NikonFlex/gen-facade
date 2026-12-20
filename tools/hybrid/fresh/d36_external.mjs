import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {strict as assert} from 'node:assert';
import {diagnose} from './d36_rows.mjs';

const datasets=['kit','skr','lev2','lev3'];
const mean=a=>a.reduce((s,v)=>s+v,0)/a.length;
const round=n=>Math.round(n*1e4)/1e4;
const read=p=>readFileSync(p,'utf8');
export function matched(plan,truth){
 const seen=new Set(),out=[];
 for(const p of plan){
  const row=truth.filter(t=>t.side===p.side&&t.level===p.level).sort((a,b)=>a.offset-b.offset);
  assert.deepEqual(row.map(({offset,width})=>({offset,width})),p.windows);
  for(const t of row){
   assert.ok(!seen.has(t.id));
   seen.add(t.id);
  }
  if(!row.length)continue;
  const windows=row.map(t=>[t.sill,t.sill+t.height]);
  const {top='NA',middle='NA',low='NA',choice}=diagnose(windows,1);
  out.push({side:p.side,level:p.level,n:row.length,top,middle,low,mm1:choice,
   mm25:diagnose(windows,25).choice,mm50:diagnose(windows,50).choice});
 }
 assert.equal(seen.size,truth.length);
 return out;
}
export function aggregate({kit,skr,lev2,lev3}){
 const lev=mean([lev2,lev3]);
 return {kit,skr,lev2,lev3,lev,families:mean([kit,skr,lev]),projects:mean([kit,skr,lev2,lev3])};
}
function table(key,rows){
 const lines=[Object.keys(rows[0]),...rows.map(r=>Object.values(r))];
 writeFileSync('docs/hybrid/d36-'+key+'.tsv',lines.map(l=>l.join('\t')).join('\n')+'\n');
}
function source(code){
 const [first,...lines]=read('docs/hybrid/atelier-transfer.tsv').trim().split('\n');
 const fields=first.split('\t');
 return lines.map(line=>Object.fromEntries(line.split('\t').map((v,i)=>[fields[i],v])))
  .filter(r=>r.code===code);
}
function compare(rows,method,metric,code='none'){
 const score=dataset=>{
  const data=rows.filter(r=>r.method===method&&r.dataset===dataset);
  assert.equal(data.length,['point','group'].includes(method)?3:1);
  return mean(data.map(r=>metric==='invalid_rate'?Number(r.invalid)/Number(r.windows):Number(r[metric])));
 };
 const values=aggregate(Object.fromEntries(datasets.map(d=>[d,score(d)])));
 return {method,code,metric,heldout:code==='none'?round(score('heldout')):'NA',
  ...Object.fromEntries(Object.entries(values).map(([k,v])=>[k,round(v)]))};
}
function run(){
 const rows=source('none'),avg=source('avg'),measurements=[];
 for(const id of datasets){
  const root='tmp/hybrid/fresh/'+(id.startsWith('lev')?'lev/':'')+'cases/'+id;
  const load=name=>JSON.parse(read(root+'/'+name+'.json'));
  const truth=load('truth');
  assert.equal(truth.length,Number(rows.find(r=>r.dataset===id).windows));
  measurements.push(...matched(load('given'),truth).map(x=>({dataset:id,...x})));
 }
 table('external-rows',measurements);
 table('transfer',['mae','valid75','invalid_rate'].flatMap(metric=>[
  ...['fixed','prop','average','point','group'].map(method=>compare(rows,method,metric)),
  ...['point','group'].map(method=>compare(avg,method,metric,'avg'))
 ]));
 console.log(measurements.length,'nonempty rows',measurements.reduce((n,r)=>n+r.n,0),'windows');
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)run();
