import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdirSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual} from 'node:util';
import {generate,elevation21} from '../fresh/synth/core.mjs';
import {lib,proposals,read} from '../gf88/scan.mjs';
import {root as prior,sample} from '../gf810/run.mjs';
import {root} from './worker.mjs';

const key=(seed,x)=>createHash('sha256').update([782,seed,x.id,x.wall,x.code,x.group].join('/')).digest('hex');
const ranked=(xs,seed)=>xs.toSorted((a,b)=>key(seed,a).localeCompare(key(seed,b)));
export function selectPairs(pool,n){
 const used=new Set(),out=[];
 for(const group of ['mirror','line','clean']){
  const start=out.length;
  for(const entry of ranked(pool.filter(x=>x.group===group),1)){
   if(used.has(entry.id))continue;
   used.add(entry.id);
   out.push({...entry,editedLeft:parseInt(key(2,entry)[0],16)<8});
   if(out.length===start+n)break;
  }
  assert.equal(out.length,start+n,'Insufficient independent homes');
 }
 return ranked(out,3);
}

function collect(item){
 const {id,project,widths}=item;
 const menu=proposals(project,widths),pool=[];
 if(['461-h10','461-h22','481-h36'].includes(id))return [];
 const bank=read(prior+'menu/'+id+'.json');
 for(const {code,issues,result} of bank.actions){
  if(!menu.has(code)||!result?.ok||code===5)continue;
  const p=menu.get(code);
  for(const [index,xs] of p.input.fixed.entries()){
   if(isDeepStrictEqual(xs,project.input.fixed[index]))continue;
   const byFloor=Object.groupBy(xs.filter(o=>o.kind==='window'),o=>Math.floor(o.b/project.input.level));
   if(!Object.values(byFloor).some(line=>line.length>=2))continue;
   const wall=index+1;
   const local=issues.filter(x=>x.wall===wall);
   const broken=local.find(v=>v.rule==='верх'&&v.before<1e-6&&v.after>=.099);
   const mirror=local.find(v=>v.rule==='симметрия'&&v.before<1-1e-6&&v.after>1e-6);
   const group=broken?'line':mirror&&issues.every(x=>x.rule==='симметрия')?'mirror':!issues.length?'clean':null;
   if(group)pool.push({id,wall,code,group,issues:local});
  }
 }
 return pool;
}

function render(item,pair){
 const {project,widths}=item;
 const p=proposals(project,widths).get(pair.code);
 const svg=[project,p].map(v=>{
  const h=generate(lib,structuredClone(v.input));
  return elevation21(h,h.walls[pair.wall-1]);
 });
 assert.equal(svg[0].match(/viewBox="[^"]+"/)[0],svg[1].match(/viewBox="[^"]+"/)[0]);
 assert.notEqual(svg[0],svg[1]);
 if(pair.editedLeft)svg.reverse();
 return svg.map(text=>'data:image/svg+xml;base64,'+Buffer.from(text).toString('base64'));
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const items=sample(),draw=selectPairs(items.flatMap(collect),5);
 const dir=root+'blind/';
 mkdirSync(dir,{recursive:true});
 const images=draw.map(x=>render(items.find(item=>item.id===x.id),x));
 const body=images.map(([a,b],i)=>'<section><b>'+(i+1)+'</b><img alt="А" src="'+a+'"><img alt="Б" src="'+b+'"></section>').join('');
 const style='body{margin:0;color:#153638;font:21px system-ui}section{display:grid;grid-template-columns:38px 1fr 1fr;gap:8px;align-items:center;text-align:center;padding:6px;border-bottom:1px solid #ccc}img{background:#edf1f0;width:100%;height:280px;object-fit:contain}';
 writeFileSync(dir+'index.html','<!doctype html><html lang="ru"><meta charset="utf-8"><title>Сравнение фасадов</title><style>'+style+'</style>'+body+'</html>');
 writeFileSync(dir+'key.json',JSON.stringify(draw)+'\n');
 console.log('Pairs',images.length);
}
