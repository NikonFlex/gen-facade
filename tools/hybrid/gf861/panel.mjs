import {pathToFileURL} from 'node:url';
import {lib} from '../gf88/scan.mjs';
import {schedule,dimensions} from '../fresh/arch37/shape.mjs';
import {compact} from '../fresh/arch37/compact.mjs';
import {alternate} from '../fresh/arch37/alternate.mjs';
import {makePlan} from '../fresh/arch37/rooms.mjs';
import * as standard from '../fresh/arch35/plan.mjs';
import {roofInput} from '../fresh/arch35/roof.mjs';
import {prepare,proposals} from '../fresh/arch34/selection.mjs';
import {roles} from '../fresh/arch34/facadeStudy.mjs';
import {decorate} from '../fresh/corpus33/candidate.mjs';
import {ids} from '../fresh/synth/aperture21.mjs';

export const briefs=[
 {id:'light',text:'Люблю большие окна. Хочу в каждой гостиной хотя бы 250 лк и окно в гостиной шириной от 1,80 м.'},
 {id:'private',text:'Скройте спальни от улицы и соседей. Не больше 20 видимых точек из 201, без окон спален прямо на соседний дом.'},
 {id:'modern',text:'Хочу минимализм. Плоская или односкатная крыша, штукатурка, бетон, ламели или металлические панели. Без пилястр и классических колонн.'},
 {id:'classic',text:'Хочу классику. Обязательны пилястры и карниз, стены из штукатурки или камня.'},
];

const schedule37=schedule(861000,0,true);
function selectSlot(index){
 const block=Math.floor(index/6),floors=1+block%2;
 const outline=['bar','compact','wing','t','bay','annex'][index%6];
 const choices=schedule37.filter(s=>s.floors===floors&&(s.small?'compact':s.outline)===outline);
 const slot=choices[Math.floor(block/2)];
 return {...slot,outline,id:'p'+String(index+1).padStart(2,'0'),block};
}
export const slots=Array.from({length:24},(_,i)=>selectSlot(i));

function layout(slot,input,seed){
 if(slot.small)return compact(input,seed);
 if(slot.plan===slot.outline)return standard.makePlan(input,seed,slot.alternate);
 return (slot.alternate?alternate:makePlan)(input,seed);
}

function site(slot,i){
 const seed=slot.seed+i;
 const raw=proposals(lib,slot,{seed,budget:1})[0];
 const p=prepare(raw,slot,i),c=p.input;
 Object.assign(c,dimensions(slot.small?'bar':slot.outline,seed,slot.small));
 if(c.plan==='bar')delete c.points;
 delete c.decks;
 if(slot.small)Object.assign(c,{deck:'none',canopy:false});
 c.span=Math.min(c.span,c.width-2);
 Object.assign(p.yard,{grade:0,front:slot.block*90,plot:[0,2,6,0][slot.block]});
 return decorate(p,1+((slot.style+slot.block)%2),seed);
}

// The panel has one central entrance, no balcony exits. This is the door snap
// of arch37/catalogue without generating or even seeing a proposed facade.
function entrance(width,n){
 const doors=Array.from({length:n},()=>[]);
 doors[0].push({u:(Math.round(width*10-9)+9)/20,width:0.9,b:0,
  t:Math.round(lib.rules.doorTop*20)/20,panes:1,kind:'entry'});
 return doors;
}
export function makeHouse(slot,i){
 const project=site(slot,i),seed=slot.seed+i;
 const plan=layout(slot,project.input,seed);
 const c=roofInput(project.input,slot.style);
 c.decor.forbid=[...new Set([...(c.decor.forbid??[]),...ids])];
 Object.assign(c,{rooms:plan.zones,roles:roles(lib,c),fixed:null});
 project.input=c;
 return {id:slot.id,outline:slot.outline,style:slot.style,seed,project,plan,doors:entrance(c.width,plan.pts.length)};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 console.log(JSON.stringify({briefs}));
 for(const slot of slots)for(let i=0;i<32;i++){
  try{console.log(JSON.stringify(makeHouse(slot,i)))}
  catch(e){
   if(e.constructor!==Error)throw e;
   console.log(JSON.stringify({id:slot.id,seed:slot.seed+i,reason:e.message}));
  }
 }
}
