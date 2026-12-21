import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {diagnose} from '../arch34/facadeStudy.mjs';
import {measureFacade} from '../arch35/facade.mjs';
import {record,losses} from '../arch35/joint.mjs';
import {hash} from '../pool32.mjs';

const read=path=>JSON.parse(readFileSync(path+'.json','utf8'));

export function compare(first,next,audit){
 for(const k of ['layout','light','privateRays','lux','rays'])assert.deepEqual(first[k],audit[k],k);
 for(const k of ['lux','rays']){
  assert.deepEqual(Object.keys(first[k]).sort(),Object.keys(next[k]).sort(),k);
  for(const study of [first,next])assert.ok(Object.values(study[k]).every(Number.isFinite));
 }
 for(const study of [first,next]){
  assert.equal(study.light,Math.min(...Object.values(study.lux)));
  assert.equal(study.privateRays,Object.values(study.rays).reduce((a,b)=>a+b,0));
 }
 return {before:first.light,after:next.light,raysBefore:first.privateRays,raysAfter:next.privateRays,
  lower:losses(first,next).light.length,points:Object.keys(first.lux).length};
}

function study(path,plan){
 const {geometry:h}=read(path+'/observed');
 const report=diagnose(h,plan,new Map());
 return record('grid',report,measureFacade(h),[]);
}

function pairs(source,derived,out){
 const result={};
 for(const row of read(derived+'/rows')){
  if(row.error)continue;
  const {id}=row,from=source+'/houses/'+id,to=derived+'/'+id;
  assert.ok(!Object.hasOwn(result,id));
  const audit=read(from+'/audit'),plan=read(from+'/plan');
  assert.equal(audit.id,id);
  assert.deepEqual(plan,read(to+'/plan'));
  assert.equal(hash(read(to+'/project')),row.hash);
  assert.equal(hash(read(from+'/project')),read(to+'/changes').source);
  result[id]=compare(study(from,plan),study(to,plan),audit.selected);
 }
 writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)pairs(...process.argv.slice(2));
