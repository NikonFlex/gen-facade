import {profiles21,variants21} from '../synth/styles21.mjs';
import {catalog21} from '../synth/registry21.mjs';
import {ids as cuts} from '../synth/aperture21.mjs';

const family=new Map(catalog21.map(([id,group])=>[id,group]));
const onHouse=id=>family.has(id)&&family.get(id)!=='garden';
// Dormers and lanterns cut the roof mesh, outside the wall-cut prohibition.
const openings=new Set([...cuts,124,125,126,132]);
function recipes(style){
 const main=profiles21.find(p=>p.id===style);
 if(!main)throw Error('Неизвестный профиль '+style);
 return [main,...variants21.filter(v=>v.id===style)];
}

function supported(c,id){
 const d=c.decor??{};
 if(!onHouse(id)||openings.has(id)||d.forbid?.includes(id)||d.families?.[family.get(id)]===0)return false;
 const decks=c.decks??[],terrace=['terrace','both'].includes(c.deck);
 if(id===103)return terrace&&!c.canopy||decks.some(t=>t.floor===1&&!t.cover&&t.across===undefined);
 if(id===107)return decks.some(t=>t.across!==undefined&&t.cover)&&(c.coverRatio??1)===1;
 if(id===106)return decks.length>=2;
 if([89,90,92].includes(id))return terrace&&(c.canopy||c.deck==='both')||decks.some(t=>t.cover||t.floor>1);
 if(family.get(id)==='deck')return terrace||c.deck==='balcony'||decks.length>0;
 if([29,36,114].includes(id))return c.roof==='gable';
 if(id===110)return ['gable','shed'].includes(c.roof);
 if(id===127)return c.roof==='flat';
 if([109,116,117].includes(id))return c.roof!=='flat';
 return true;
}

export function styleOptions(input,style){
 const original=input.decor?.items??[],seen=new Set([original.join(',')]),options=[];
 for(const recipe of recipes(style)){
  const request=recipe.items.filter(id=>supported(input,id));
  if(!request.length)continue;
  const items=[...new Set([...request,...original])];
  if(seen.has(items.join(',')))continue;
  seen.add(items.join(','));
  const next=structuredClone(input);
  next.decor={...next.decor,items};
  options.push({name:recipe.label,input:next});
 }
 return options;
}

export function evidence(h,style){
 const used=new Set((h.decor?.log??[]).filter(r=>r.status==='applied'&&r.count>0).map(r=>r.id));
 let best=[];
 for(const recipe of recipes(style)){
  const matches=recipe.items.filter(id=>onHouse(id)&&used.has(id));
  if(matches.length>best.length)best=matches;
 }
 return best;
}
