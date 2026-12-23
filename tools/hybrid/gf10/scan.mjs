import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {existsSync,mkdirSync,readFileSync,renameSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {openHouse,row} from '../gf9/data.mjs';
import {catalogue} from '../gf91/data.mjs';
import {projectFor} from '../gf91/groups.mjs';
import {blank,draw,programs} from './layout.mjs';
import {early,judge} from './judge.mjs';

export const root='outputs/gf10/';
export const read=file=>JSON.parse(readFileSync(file));
export const themes={plaster:3,brick:7,wood:17};
const hash=s=>createHash('sha256').update(s).digest('hex');
const rank=item=>hash('gf10/782/'+item.id);
const sample=items=>items.sort((a,b)=>rank(a).localeCompare(rank(b))).slice(0,48);
export function panels(){
 const data={train:sample(read('outputs/gf91/train.json')),
  main:sample(read('outputs/gf91/test.json')),
  repeat:sample(read('outputs/gf91/confirm/outputs/gf91/test.json'))};
 const all=Object.values(data).flat();
 for(const k of ['id','key'])assert.equal(new Set(all.map(i=>i[k])).size,144);
 return data;
}

export function paint(project,fixed,material){
 assert(Object.hasOwn(themes,material));
 return {...project,input:{...project.input,fixed,theme:themes[material],material,colors:{}}};
}

export function book(lists){
 const options=[],groups={},index=new Map();
 for(const [name,list] of Object.entries(lists)){
  const used=new Set();
  for(const entry of list){
   const key=JSON.stringify(entry.fixed);
   if(!index.has(key)){
    index.set(key,options.length);
    options.push(entry);
   }
   used.add(index.get(key));
  }
  groups[name]=[...used];
 }
 return {options,groups};
}

function prepare(state){
 const {lib,project}=state.ctx;
 const {input}=project;
 const design=draw(lib,blank(input));
 const axes=programs(input,input.fixed);
 const edit=catalogue('plaster').map(a=>({fixed:projectFor(state,a).input.fixed}));
 return book({design,axes,edit});
}

export function evaluate(state,option){
 const outcomes={};
 for(const m of Object.keys(themes)){
  const p=paint(state.ctx.project,option.fixed,m);
  const reason=early(state,p);
  const r=reason?{ok:false,reason,early:true}:row(judge(state,p));
  if(r.ok)assert.equal(r.material,m);
  outcomes[m]=r;
 }
 return {...option,outcomes};
}

function scan(item){
 const state=openHouse(item),base=row(state.base);
 base.windows=state.ctx.project.input.fixed.flat().filter(o=>o.kind==='window').length;
 const {groups,options}=prepare(state);
 return {...item,base,groups,options:options.map(o=>evaluate(state,o))};
}

export function save(path,data){
 assert(!existsSync(path));
 writeFileSync(path+'.new',JSON.stringify(data),{flag:'w'});
 renameSync(path+'.new',path);
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [split,part='0',total='1']=process.argv.slice(2);
 if(split==='select')save(root+'panel.json',panels());
 else{
  const items=read(root+'panel.json')[split];
  mkdirSync(root+split,{recursive:true});
  for(const [i,item] of items.entries()){
   const file=root+split+'/'+item.id+'.json';
   if(i%+total!==+part||existsSync(file))continue;
   const start=Date.now(),data=scan(item);
   save(file,data);
   const count=k=>data.options.flatMap(o=>Object.values(o.outcomes)).filter(r=>r[k]).length;
   console.log(item.id,Date.now()-start,data.groups.design.length,data.options.length,count('early'),count('ok'));
  }
 }
}
