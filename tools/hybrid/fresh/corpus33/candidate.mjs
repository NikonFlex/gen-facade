import assert from 'node:assert/strict';
import {plots} from '../synth/yard.mjs';
import {profiles21} from '../synth/styles21.mjs';
import {check31} from '../synth/check31.mjs';
import {describe} from '../world33/scene.mjs';
import {hash} from '../pool32.mjs';

export function configCheck({styles,seed,budget,quota}){
 assert.ok([seed,budget,quota].every(v=>Number.isSafeInteger(v)&&v>0));
 assert.ok(styles.length&&styles.every(id=>profiles21.some(p=>p.id===id)));
 assert.equal(styles.length,new Set(styles).size);
}

export function checkRelease(rows,{styles,quota}){
 assert.equal(rows.length,styles.length*2*quota);
 for(const key of ['id','signature'])assert.equal(new Set(rows.map(r=>r[key])).size,rows.length);
 for(const style of styles)for(const floors of [1,2]){
  const count=rows.filter(r=>r.style===style&&r.floors===floors).length;
  assert.equal(count,quota,'Нарушена квота '+style+' / '+floors);
 }
}

export function dominant(main,{exposedMain,zones}){
 const areas=new Map([[main,exposedMain]]);
 for(const {material,exposed} of zones)areas.set(material,(areas.get(material)??0)+exposed);
 const [winner,area]=[...areas].sort((a,b)=>b[1]-a[1])[0];
 if(!(area>0))throw Error('Нет открытой отделки');
 return winner;
}

// Переводим огибающий прямоугольник сада из XZ в координаты плана XY.
export function decorate(data,count,seed){
 const p=structuredClone(data);
 const {input,yard}=p;
 assert.ok([1,2].includes(input.floors));
 const {ring}=plots[yard.plot],xs=ring.map(q=>q[0]),ys=ring.map(q=>-q[1]);
 const x=Math.max(...xs),y=Math.max(...ys);
 input.plot={front:yard.front,bounds:[Math.min(...xs),Math.min(...ys),x,y],streets:{front:[0]}};
 const gap=1+seed%4,center=Math.round(input.width/2)||6;
 input.neighbours=[
  {id:'B',bounds:[center-6,y+gap,center+6,y+gap+8],top:5+seed%5},
  {id:'C',bounds:[x+gap,0,x+gap+7,10],top:4+seed%4}
 ].slice(0,count);
 return JSON.parse(JSON.stringify(p));
}

// Те же три слагаемых, что у search31.evaluate. Отдельно проверяем их на контрольных входах.
function rate(h,review,style){
 const {items}=profiles21.find(p=>p.id===style);
 const hits=items.filter(id=>review.applied.includes(id)),rules=hits.length/items.length;
 const shift=h.metrics.balance.walls[0].all.abs;
 const balance=shift===null?0:Math.max(0,1-2*shift);
 const score=(rules+Number(review.outlets>0)+balance)/3;
 const {plan,floors,roof,gableForm,deck,finish,grid,casing,rise}=h.c;
 const features=[plan,floors,roof,gableForm??'',deck,finish,grid,casing,
  h.blocks.length,Math.round(rise*2),Math.round(review.windows/4)];
 return {hits,rules,balance,score,features};
}

export function inspect(lib,project,style,id){
 const observed=describe(lib,lib.houses,'G1',project);
 const {geometry:h,garden}=observed;
 const review=check31(h);
 if(!garden||!review.applied.length||![1,2].includes(h.c.floors))throw Error('Неполная сцена');
 const {plan,roof,floors}=h.c;
 const {grade,plot}=project.yard;
 const material=dominant(h.c.material,h.metrics.finishes);
 const row={...review,...rate(h,review,style),signature:hash(review.signature),
  id,style,project,plan,roof,floors,material,grade,plot,garden:garden.style,
  neighbours:observed.neighbours.length,top:h.walls[0].top};
 return {row,observed};
}
