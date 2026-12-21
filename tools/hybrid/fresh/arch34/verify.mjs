import {connected} from './connected.mjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {inspect} from '../corpus33/candidate.mjs';
import {makePlan,checkPlan,planSvg} from './plan.mjs';
import {roofInput,roofSvg} from './roof.mjs';
import {chooseFacade} from './facade.mjs';
import {sheet} from '../synth/core.mjs';
import {controls,releaseCheck} from './audit.mjs';
import {proposals,prepare,schedule,config} from './selection.mjs';

const [source,site]=process.argv.slice(2);
const {lib}=load(source);
const read=name=>readFileSync(site+'/'+name,'utf8');
const cards=JSON.parse(read('projects.json'));
releaseCheck(cards);
function repeat(card){
 const {id,style,seed}=card,slot=schedule(style),i=seed-config.seed;
 const source=prepare(proposals(lib,slot)[i],slot,i);
 const plan=makePlan(source.input,seed);
 const pick=chooseFacade(lib,roofInput(source.input,style,seed),plan);
 const project=JSON.parse(JSON.stringify({...source,input:pick.input}));
 const {observed}=inspect(lib,project,style,id),h=observed.geometry;
 const file=name=>read('houses/'+id+'/'+name);
 const same=(name,value)=>assert.ok(file(name)===JSON.stringify(value),id+' / '+name);
 checkPlan(plan,h);
 same('base.json',source);
 same('project.json',project);
 same('plan.json',plan);
 same('observed.json',observed);
 const audit=JSON.parse(file('audit.json'));
 assert.deepEqual(JSON.parse(JSON.stringify(pick.report)),audit.facade);
 assert.deepEqual(controls(lib,source.input,h,plan),audit.comparison);
 assert.equal(roofSvg(h),file('roof.svg'));
 assert.equal(sheet(h),file('sheet.svg'));
 for(const f of plan.floors){
  connected(f,[h.walls[0].openings.find(o=>o.kind==='entry').u,0]);
  assert.equal(planSvg(plan,h,f.floor),file('floor'+f.floor+'.svg'));
 }
 console.log(id,'ok');
}
cards.forEach(repeat);
