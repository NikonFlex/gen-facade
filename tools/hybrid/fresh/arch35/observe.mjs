import assert from 'node:assert/strict';
import {generate,sheet} from '../synth/core.mjs';
import {measure,variant} from '../arch34/audit.mjs';
import {roofInput as oldRoof} from '../arch34/roof.mjs';
import {makePlan,checkPlan,planSvg} from './plan.mjs';
import {roofSvg,roofReport} from './roof.mjs';
import {garage} from './garage.mjs';
import {inspect} from '../corpus33/candidate.mjs';
import {siteSvg} from '../arch34/site.mjs';
import {hash} from '../pool32.mjs';
import {link25} from '../synth/project25.mjs';
import {profiles21} from '../synth/styles21.mjs';

export function render(lib,{row,base,seed,plan,facade,evidence}){
 const {id,style,project}=row;
 const {input}=project;
 const {observed,row:again}=inspect(lib,project,style,id),h=observed.geometry;
 assert.deepEqual(JSON.parse(JSON.stringify(again)),row);
 checkPlan(plan,h);
 const other=makePlan(base.input,seed,!plan.alternate);
 function observe(c,p,verify=true){
  const scene=generate(lib,c);
  if(verify)checkPlan(p,scene);
  return measure(scene,p.zones);
 }
 const old=oldRoof(base.input,style,seed);
 const {rooms,roles,order,rhythm,composition}=input;
 const prevRoof={...old,rooms,roles,order,rhythm,composition,
  decor:{...old.decor,forbid:input.decor.forbid}};
 const final=measure(h,plan.zones);
 assert.equal(final.layout,facade.selected.layout);
 const comparison={
  noRooms:variant(()=>observe({...input,rooms:[]},plan,false)),
  otherPlan:variant(()=>observe({...input,rooms:other.zones},other)),
  oldRoof:variant(()=>observe(prevRoof,plan)),final,
 };
 const [composition34,rhythm34,order34]=facade.previous.name.split('/');
 const previousInput={...input,composition:composition34,rhythm:rhythm34,order:order34};
 const before=generate(lib,previousInput);
 assert.equal(measure(before,plan.zones).layout,facade.previous.layout);
 const building=garage(observed.plan.zones,input.seed%4===0);
 const roof=roofReport(h,style);
 const audit={roof,facade,comparison,evidence,garage:building};
 const data={'project.json':project,'observed.json':observed,'plan.json':plan,'audit.json':audit,
  'base.json':base,'roof.svg':roofSvg(h),'sheet.svg':sheet(h),'before.svg':sheet(before),
  'site.svg':siteSvg(observed,building)};
 for(const f of plan.floors)data['floor'+f.floor+'.svg']=planSvg(plan,h,f.floor);
 const {width,depth,floors}=input;
 const compare=facade.previous.layout!==final.layout?{
  href:'studio/'+link25({...project,input:previousInput}),
  light:[facade.previous.light,facade.selected.light],rays:[facade.previous.privateRays,facade.selected.privateRays],
  failure:[facade.previous,facade.selected].map(r=>r.composition35.failRate)
 }:null;
 const card={compare,id,style,seed,width,depth,floors,alternate:plan.alternate,scheme:plan.scheme,
  label:profiles21[style-1].label,area:h.storeys.reduce((s,v)=>s+v.area,0),
  outline:row.plan,plan:lib.plans[row.plan].name,roof:roof.label,roofText:roof.explanation,
  material:lib.materials[row.material].title??lib.materialNames[row.material],plot:observed.garden.plot,
  garden:observed.garden.style,neighbours:row.neighbours,grade:row.grade,garage:building,
  applied:row.applied,skipped:row.skipped,openings:row.openings,windows:row.windows,
  labels:observed.house.labels,evidence,lot:observed.garden,facade:facade.explanation,
  rooms:plan.floors.map(f=>f.rooms.length),extraExit:h.walls.some(w=>w.openings.some(o=>o.kind==='exit')),
  comparison,changed:facade.previous.layout!==final.layout,quality:facade.selected.composition35,
  signature:row.signature,hash:hash(project),image:'images/'+id+'.webp',href:'studio/'+link25(project)};
 return {data,card};
}
