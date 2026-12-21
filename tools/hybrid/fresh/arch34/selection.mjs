import {proposals31} from '../synth/proposals31.mjs';
import {decorate} from '../corpus33/candidate.mjs';
import {variant} from './audit.mjs';

export const schedule=style=>({style,plan:['bar','wing','court'][(style-1)%3],floors:2-style%2});
export const config={seed:34100,budget:36,target:3};
const fields=['material','roof','garden','plot','grade','neighbours'];

export function proposals(lib,slot){
 const {style,plan,floors}=slot;
 const houses=lib.houses.filter(r=>r.style===style&&!r.locked&&r.input.plan===plan&&r.input.floors===floors);
 if(!houses.length)throw Error('Нет исходных карточек профиля '+style);
 return proposals31({...lib,houses},null,{...config,mode:'free',style});
}

export function prepare(raw,slot,i){
 const p=structuredClone(raw),c=p.input;
 delete c.wings;
 delete c.decks;
 if(c.finish==='wings')c.finish='base';
 c.entryAt=.5;
 c.width=slot.plan==='bar'?11+((i+slot.style)%3)*.5:13+(slot.style+i)%3;
 c.depth=slot.plan==='bar'?c.width+.5*(i%3):9+((slot.style+i)%4)*.5;
 if(['balcony','both'].includes(c.deck))c.deck='terrace';
 if(c.points){
  const join=slot.plan==='wing'?c.points[2][1]:c.points[4][1];
  for(const p of c.points)if(p[1]===join)p[1]=(5.1+.2*((slot.style+i)%3))/c.depth;
 }
 if(c.depth>9)p.yard.grade=0;
 if((slot.style+i)%2===0&&p.yard.grade===0){
  const wall={bar:2,wing:4,court:6}[c.plan];
  const end=c.plan==='bar'?c.width*(.49+.04*((config.seed+i)%3)):c.points[wall][0]*c.width;
  c.decks=[{wall,floor:1,u:c.plan==='bar'?c.width-end/2:end/2,span:Math.min(3.2,end-1),projection:1.55}];
 }
 c.span=Math.min(c.span,c.width-2);
 p.yard.front=[0,90,180,270][(i+slot.style)%4];
 p.yard.day=[80,172,355][(slot.style+2*i)%3];
 if(p.yard.priority==='view')p.yard.priority='street';
 return decorate(p,(slot.style+i)%3,c.seed);
}

export function weight(r,used){
 const fresh=fields.filter(k=>!used.some(u=>u[k]===r[k]));
 return [fresh.length,r.hits.length,r.applied.length];
}

function higher(a,b){
 const pos=a.findIndex((v,i)=>v!==b[i]);
 return pos!==-1&&a[pos]>b[pos];
}

export function select(lib,slot,used,build){
 const pool=[],attempts=[];
 for(const [i,p] of proposals(lib,slot).entries()){
  const seed=config.seed+i,base=prepare(p,slot,i);
  const item=variant(()=>build(base,seed));
  if(item.error){attempts.push({seed,error:item.error});continue}
  const {row}=item;
  if(used.some(r=>r.signature===row.signature)){
   attempts.push({seed,error:'Повтор объёма'});continue;
  }
  const score=weight(row,used);
  pool.push({item,score});
  attempts.push({seed,score,signature:row.signature});
  if(pool.length>=config.target)break;
 }
 if(!pool.length)return {attempts};
 const winner=pool.reduce((a,b)=>higher(b.score,a.score)?b:a);
 return {attempts,winner:winner.item};
}
