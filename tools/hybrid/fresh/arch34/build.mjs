import assert from 'node:assert/strict';
import {cpSync,mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {hash} from '../pool32.mjs';
import {load} from '../world33/cases.mjs';
import {studio} from '../corpus33/studio.mjs';
import {inspect} from '../corpus33/candidate.mjs';
import {profiles21} from '../synth/styles21.mjs';
import {link25} from '../synth/project25.mjs';
import {generate,sheet} from '../synth/core.mjs';
import {makePlan,checkPlan,planSvg} from './plan.mjs';
import {roofInput,roofReport,roofSvg} from './roof.mjs';
import {chooseFacade} from './facade.mjs';
import {releaseCheck,controls,conflicts} from './audit.mjs';
import {schedule,select,config} from './selection.mjs';
import {siteSvg} from './site.mjs';

const [source,dir,part='0/1']=process.argv.slice(2);
const {lib}=load(source);
const dest=dir+'/site';
const json=data=>JSON.stringify(data,(_,v)=>{
 if(typeof v==='number')assert.ok(Number.isFinite(v));
 return v;
});
const save=(path,data)=>writeFileSync(path,typeof data==='string'?data:json(data),{flag:'wx'});
const idFor=style=>'h'+String(style).padStart(2,'0');
function build(slot,base,seed){
 const plan=makePlan(base.input,seed);
 const input=roofInput(structuredClone(base.input),slot.style,seed);
 const facade=chooseFacade(lib,input,plan);
 const project=JSON.parse(json({...base,input:facade.input}));
 const {row,observed}=inspect(lib,project,slot.style,idFor(slot.style));
 const h=observed.geometry;
 assert.equal(h.c.plan,slot.plan);
 assert.equal(h.c.floors,slot.floors);
 assert.deepEqual(h.c.rooms,plan.zones);
 assert.deepEqual(conflicts(h,plan.zones),[]);
 checkPlan(plan,h);
 if(h.decor.parts.some(r=>r.cut))throw Error('Несогласованный вырез');
 return {row,seed,base,plan,facade:facade.report};
}

function card(item,observed,audit){
 const {row:r,seed,facade}=item;
 const {style,id,project,grade,garden,neighbours,applied,skipped,openings,floors}=r;
 const {width,depth}=project.input;
 const material=lib.materials[r.material].title??lib.materialNames[r.material];
 const {house,geometry:h}=observed;
 const area=h.storeys.reduce((s,v)=>s+v.area,0);
 const label=profiles21.find(p=>p.id===style).label;
 return {id,seed,style,label,plan:lib.plans[r.plan].name,roof:lib.roofs[r.roof],form:h.c.gableForm,
  material,plot:observed.garden.plot,width,depth,grade,garden,neighbours,area,
  applied,skipped,openings,floors,hash:hash(project),image:'images/'+id+'.webp',href:'studio/'+link25(project),
  labels:house.labels,facade:facade.explanation,roofText:audit.roof.explanation,
  windows:r.windows,lot:observed.garden,hits:r.hits,rooms:item.plan.floors.map(f=>f.rooms.length),
  outlet:r.outlets,comparison:audit.comparison,changed:facade.changed,signature:r.signature};
}

function publish(item){
 const {row,base,plan,facade}=item;
 const {observed,row:again}=inspect(lib,row.project,row.style,row.id);
 assert.deepEqual(JSON.parse(json(again)),row);
 const h=observed.geometry;
 checkPlan(plan,h);
 const comparison=controls(lib,base.input,h,plan);
 assert.equal(comparison.final.layout,facade.selected.layout);
 const audit={roof:roofReport(h),facade,comparison};
 const path=dest+'/houses/'+row.id;
 mkdirSync(path);
 const data={'project.json':row.project,'observed.json':observed,'plan.json':plan,
  'audit.json':audit,'base.json':base,'roof.svg':roofSvg(h),'sheet.svg':sheet(h),'site.svg':siteSvg(observed)};
 if(!comparison.original.error)data['before.svg']=sheet(generate(lib,base.input));
 for(let i=1;i<=row.floors;i++)data['floor'+i+'.svg']=planSvg(plan,h,i);
 for(const [name,value] of Object.entries(data))save(path+'/'+name,value);
 return card(item,observed,audit);
}

// Workers prepare independent offers. Only the final pass uses running coverage counts.
function preparePool(style){
 const slot=schedule(style);
 const found=[];
 const {attempts}=select(lib,slot,[],(base,seed)=>{
  const item=build(slot,base,seed);
  found.push(item);
  return item;
 });
 save(dir+'/'+style+'.json',{attempts,found});
 console.log(style,found.length,attempts.length,attempts.find(a=>a.error)?.error??'');
}

function finish(){
 const final=[],used=[],log=[];
 for(const {id:style} of profiles21){
  const {attempts,found}=JSON.parse(readFileSync(dir+'/'+style+'.json'));
  const slot=schedule(style);
  const {winner,attempts:replay}=select(lib,slot,used,(base,seed)=>{
   const item=found.find(r=>r.seed===seed);
   if(item){assert.deepEqual(item.base,base);return item}
   const previous=attempts.find(a=>a.seed===seed);
   if(previous?.error)throw Error(previous.error);
   assert.ok(!previous,'Отсутствует принятый вариант');
   return build(slot,base,seed);
  });
  if(!winner)throw Error('Дефицит '+style+' '+json(replay.slice(0,3)));
  final.push(winner);
  used.push(winner.row);
  log.push({style,seed:winner.seed,attempts:replay});
 }
 releaseCheck(used);
 mkdirSync(dest);
 for(const name of ['studio','houses'])mkdirSync(dest+'/'+name);
 studio(source,dest);
 const html=dest+'/studio/index.html';
 writeFileSync(html,readFileSync(html,'utf8').replaceAll('Галерея 3.3','Галерея 3.4'));
 cpSync(new URL('./gallery/',import.meta.url),dest,{recursive:true});
 save(dest+'/projects.json',final.map(publish));
 save(dest+'/report.json',{config,training:false,log});
}
if(part==='finish')finish();
else{
 const [i,n]=part.split('/').map(Number);
 for(const {id} of profiles21)if(Math.floor((id-1)/2)%n===i)preparePool(id);
}
