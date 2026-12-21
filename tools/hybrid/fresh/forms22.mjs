import {profiles21} from './synth/styles21.mjs';
import {generate,Constraint} from './synth/core.mjs';

// Design hypotheses for a synthetic comparison. Fraction is rise / half-width.
export const focus=[1,4,5,8,9,15,19,21];
const recipes=[
 ['flat',0,'wide','clear',93,59,57],
 ['flat',0,'band','clear',93,64,97,57],
 ['shed',.28,'wide','clear',90,64,103],
 ['gable',.64,'tall','clear',36,64,90],
 ['hip',.38,'tall','fan',65,90,98],
 ['gable',.52,'tall','half',65,47,75],
 ['shed',.32,'wide','clear',103,64,98],
 ['gable',.34,'narrow','half',91,95,54,60],
 ['half',.62,'tall','half',1,2,3,60],
 ['gable',.56,'tall','fan',37,65,91,95],
 ['hip',.35,'tall','half',89,60,10],
 ['hip',.48,'tall','clear',90,64,99],
 ['hip',.4,'tall','fan',89,5,6,7,60],
 ['hip',.33,'tall','fan',89,69,60,41],
 ['cross',.65,'narrow','thirds',8,60,75,42],
 ['hip',.44,'tall','thirds',49,67,70,5,6,7],
 ['gable',.57,'tall','half',49,67,45,37],
 ['gable',.58,'tall','half',75,60,47,9],
 ['gable',.44,'wide','clear',92,50,63,109,110],
 ['hip',.24,'wide','clear',51,11,42,64],
 ['hip',.31,'narrow','clear',22,66,105,99],
 ['gable',.49,'tall','half',47,60,11],
 ['hip',.37,'tall','fan',89,86,60,39],
 ['gable',.33,'tall','clear',22,66,86]
];
const groups=[[5,6,7],[111,116,117,118,119]];
const unique=items=>[...new Set(items)];
export function resolveSets(log){
 const rows=log.filter(r=>r.status==='applied');
 return groups.flatMap(group=>{
  const parts=rows.filter(r=>group.includes(r.id));
  const all=group[0]===111?[109,...group]:group;
  return parts.some(p=>all.some(id=>!rows.some(r=>r.wall===p.wall&&r.id===id)))?group:[];
 });
}
function shape(c,kind,k){
 const bar=c.plan==='bar'&&!c.points&&!c.bay&&!c.recess;
 if(kind==='cross'||kind==='half'){
  if(bar)c.gableForm=kind;
  kind='gable';
 }
 if(kind==='hip'&&(!['cut','bar'].includes(c.plan)||c.points||c.bay))kind='gable';
 if(kind==='gable'&&!c.gableForm&&k===4&&[6,10,11,18,22].includes(c.style))c.fold=.48;
 c.roof=kind;
}
function entrance(c,id,k){
 const portico=[1,2,3,4,5,7,8,9,10,11,12,13,14,19,21,23].includes(id);
 c.deck=portico?'terrace':'none';
 if(c.floors>1&&[2,8,10,21].includes(id)&&k!==2)c.deck='both';
 c.entryAt=[1,2,4,6,7,15,20,21,24].includes(id)?(k%2?.38:.62):.5;
 c.canopy=c.deck==='terrace'&&id!==7;
 c.span=Math.min(c.width*.64,2*Math.min(c.entryAt,1-c.entryAt)*c.width-1.1,id===19?7.8:5.8);
 c.projection=id===19?2.45:1.85;
}
export function scheme({style:id,input},k){
 const [kind,pitch,profile,grid,...extra]=recipes[id-1];
 const c={...input,grid,profile,style:id,composition:id===21?'quiet':'balanced',rhythm:'regular'};
 shape(c,kind,k);
 delete c.style;
 c.rise=c.roof==='flat'?.4:Math.min(4,+(c.width*pitch/2).toFixed(3));
 c.casing=[6,8,10,11,13,15,16,19,22].includes(id)?'board':'plain';
 c.finish=[1,3,5,8,12,19,20].includes(id)&&c.floors>1?'base':'plain';
 c.secondary=[1,3,5,19].includes(id)?'slats':'stone';
 if(!input.fixed&&!input.keep?.length)entrance(c,id,k);
 const exclude=[114,115,175,106,107,125,132];
 if(id===15)exclude.push(5,6,7);
 if(id===9)exclude.push(4);
 if(c.roof==='flat')exclude.splice(exclude.indexOf(132),1);
 const items=unique([...extra,...profiles21[id-1].items]).filter(i=>!exclude.includes(i));
 if(items.includes(117))items.push(109,111,116,118,119);
 c.decor={items:unique(items)};
 if(id===9)c.decor.overrides=Object.fromEntries([1,2,3].map(i=>[i,{color:'#443027'}]));
 return c;
}
function lowerWing(c,id,k){
 const garage=id===1&&k===0;
 const depth=garage?4.2:[3.8,4.6,5.1][k%3];
 const roof=garage||id===1?'flat':id===8?'shed':'gable';
 c.wings=[{wall:1,from:.5,to:c.depth-.5,depth,floors:1,roof,rise:roof==='flat'?0:1.45}];
 if(garage){
  c.keep=[{wall:4,openings:[]}];
  c.decor.required=[175];
  c.decor.overrides={175:{wall:4}};
 }
}
export function extension(row,k){
 const {input,style:id}=row;
 if(input.fixed||input.keep?.length||input.points||input.wings?.length)throw Error('Только для свободной синтетики');
 const c=scheme(row,k);
 delete c.gableForm;
 Object.assign(c,{plan:'bar',floors:k===1?1:2,width:[12,10,13,15,11][k],depth:[9,7,10,9,8][k]});
 entrance(c,id,k);
 if(id===15)c.gableForm='cross';
 if(id===9)c.gableForm='half';
 if(id===19)c.rise=c.width*.22;
 if(k===1){
  c.plan=id===21?'court':'bay';
  if(c.roof==='hip')c.roof='gable';
  delete c.gableForm;
 }else if(k===2&&id===19){
  c.rise=3.25;
  c.decor.items.unshift(125);
 }else if(k===3&&id===21){
  c.plan='court';c.roof='gable';
  c.recess={left:4,right:11,depth:5};
  c.decks=[{wall:3,across:5,u:2.5,floor:1,span:3,cover:true}];
  c.decor.items.unshift(107);
 }else if(k===4&&id===5){
  c.width=12;c.depth=7.8;c.span=3.6;c.projection=2.1;
  c.decks=[{wall:2,u:6,floor:2,span:5.4,projection:2.7}];
 }else lowerWing(c,id,k);
 if(id===15&&k===0){
  c.decor.hearth={wall:0,u:3.5};
  c.decor.overrides={114:{color:'#804337'},115:{color:'#473932'}};
 }
 return c;
}
export function compose(lib,input){
 let c=input;
 const omitted=[];
 for(let step=0;step<=groups.length;step++){
  const h=generate(lib,c);
  const drop=resolveSets(h.decor.log);
  if(!drop.length)return {h,input:c,omitted};
  omitted.push(...drop);
  c={...c,decor:{...c.decor,items:c.decor.items.filter(id=>!drop.includes(id))}};
 }
 throw new Constraint('Не удалось согласовать детали');
}
