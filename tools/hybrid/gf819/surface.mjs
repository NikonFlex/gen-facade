import assert from 'node:assert/strict';
import {lab} from '../fresh/synth/colour.mjs';

const EPS=1e-6;
const BELT_HEIGHT=.60;

function bands(input,before){
 assert.equal(input.finish,'base','У дома нет пояса первого этажа');
 assert.equal((input.bands??[]).length,0,'У дома есть отдельные полосы отделки');
 assert(before?.walls?.length,'Для сужения нужен исходный дом');
 assert.equal(before.c.finish,'base');
 assert.equal(before.c.secondary,input.secondary);
 assert(before.c.level>BELT_HEIGHT);
 return before.walls.map(({length,index},wall)=>{
  assert.equal(index,wall);
  assert(Number.isFinite(length)&&length>0);
  return {wall,from:0,to:length,bottom:0,top:BELT_HEIGHT,role:'accent',material:input.secondary};
 });
}

export function makeProject(base,option,before){
 const {material,theme,reduce}=option;
 assert(Number.isInteger(theme)&&typeof material==='string'&&material.length>0);
 assert.equal(typeof reduce,'boolean');
 const project=structuredClone(base);
 const {input}=project;
 input.theme=theme;
 input.material=material;
 if(input.colors&&Object.keys(input.colors).length)input.colors={};
 if(reduce){
  input.bands=bands(input,before);
  input.finish='plain';
 }
 return project;
}

function contrastOf(windows,finishes,colors){
 const trimLab=lab(colors.trim);
 const distance=hex=>Math.hypot(...lab(hex).map((v,i)=>v-trimLab[i]));
 const distances=[distance(colors.main),...finishes.zones.map(z=>distance(z.color))];
 const totals=distances.map(()=>0);
 for(const i of windows){
  const {main,parts}=finishes.visible.borders[i];
  const lengths=[main,...parts];
  assert.equal(lengths.length,distances.length);
  lengths.forEach((v,j)=>{
   assert(Number.isFinite(v)&&v>=0);
   totals[j]+=v;
  });
 }
 const total=totals.reduce((sum,v)=>sum+v,0);
 return total>0?totals.reduce((sum,v,i)=>sum+v*distances[i],0)/total:null;
}

export function facts(h){
 const entries=h.walls.flatMap((w,i)=>w.openings.filter(o=>o.kind==='entry').map(()=>i));
 assert.equal(entries.length,1,'Требуется единственная входная дверь');
 const [wall]=entries;
 const windows=h.walls[wall].openings.flatMap((o,i)=>o.kind==='window'?[i]:[]);
 const finishes=h.metrics.finishes.walls[wall];
 const {area,main:exposed}=finishes.visible;
 assert(Number.isFinite(area)&&area>EPS&&exposed>=0&&exposed<=area+EPS);
 const mainShare=exposed>EPS?Math.min(1,exposed/area):0;
 const {main,trim}=h.colors;
 const contrast=contrastOf(windows,finishes,h.colors);
 return {wall,area,mainShare,main,trim,material:h.c.material,contrast,windowCount:windows.length};
}

function verifyZone(actual,expected){
 for(const k of ['wall','role','material'])assert.equal(actual[k],expected[k]);
 for(const k of ['from','to','bottom','top'])assert(Math.abs(actual[k]-expected[k])<=EPS,k);
}

export function verifyZones(before,h,{reduce}){
 const old=before.metrics.finishes.zones;
 const zones=h.metrics.finishes.zones;
 assert.equal(h.c.secondary,before.c.secondary);
 assert.equal(zones.length,old.length);
 const target=reduce?bands(before.c,before):old;
 assert.equal(target.length,zones.length);
 assert.equal(h.c.finish,reduce?'plain':before.c.finish);
 zones.forEach((z,i)=>{
  verifyZone(z,target[i]);
  assert.equal(z.color,h.colors[z.role]);
  if(reduce){
   verifyZone(old[i],{...target[i],top:before.c.level});
   assert(z.exposed>EPS&&z.exposed<=old[i].exposed+EPS);
  }else assert(Math.abs(z.exposed-old[i].exposed)<=EPS,'Изменилась видимая площадь зоны');
 });
}
